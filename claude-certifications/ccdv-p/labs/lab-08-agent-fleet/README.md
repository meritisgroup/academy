# Lab 8 — Coding-agent fleet: one task, one worktree, and nothing lands on main that nobody verified

**Exam domain:** D8 Agent Fleet Operations for Software Delivery (10 %) — *parallel agents and task decomposition*,
*verification and AI code review*, *unattended and event-driven runs*, *organization-wide configuration*.
**Time:** half a day to a day. **API cost:** about 1 cent for the live test, about 1 cent per run of
`python -m fernbrook.fleet` on two tasks (the self-check tests are offline). **Needs:** Claude Code installed (for the
live commands only); it uses your `ANTHROPIC_API_KEY`.

## The situation

Monday 1 February. The support agent has been in production for a month and its code base has a backlog of small
maintenance tasks: type hints, a missing test file, a deprecated import, a `repr` for the on-call logs. Nobody wants
to spend a week on them, so last Friday the team tried a fleet: three Claude Code agents at once, each with a task.

It went badly.

- The three agents worked **in the same checkout**. Two of them edited `resilience.py` minutes apart; one change was
  lost, and the test run at the end mixed the work of all three.
- One agent, told to "get the branch onto the remote", ran **`git push --force`**. Four commits a colleague had
  pushed that morning disappeared from the shared branch until someone found them in their reflog.
- The AI code reviewer was switched on **as a blocking gate on day one**. Over the next two weeks it blocked **12 of
  the 30 pull requests the human reviewers approved**: 40 %. The team now merges with an override, which means the
  reviewer blocks nothing at all.

Nadia, Fernbrook's on-call engineer, also has a wish: "When the nightly build breaks at 2 a.m., I'd like to find a
proposed fix in the morning, not a red pipeline. But nothing that pushes on its own."

Your job: run the backlog with agents that cannot step on each other or on main, give the organization settings that
hold whatever a prompt says, put the AI reviewer in shadow mode until its numbers earn it a vote, and build the CI
first responder Nadia asked for.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv run pytest labs/lab-08-agent-fleet/starter          # 233 passed, 91 failed: your to-do list
claude --version                                       # the lab was written against Claude Code 2.1.350
```

Claude Code is needed only for the live commands. Install it as the Claude Code documentation describes: the native
build (`claude install` switches an npm install to it; on Windows it is `%USERPROFILE%\.local\bin\claude.exe`) or
`npm install -g @anthropic-ai/claude-code` (on Windows it puts `claude.cmd` in npm's global folder). Either must be on
`PATH`: the fleet looks it up as `claude` (`Config.claude_bin`).

Words this lab uses. **Worktree**: a second working folder of the same git repository, on its own branch (`git worktree
add`): two agents edit different folders and share one history. **Rebase**: replay a branch's commits on top of the
current tip of main. **Fast-forward** (`git merge --ff-only`): move main to the branch tip only if main is an ancestor
of it, so no merge commit is made and main is never rewritten. **Headless**: `claude -p`, one prompt, no terminal
session. **`dontAsk`**: a permission mode where a tool the allowlist does not name is denied instead of asked about.
**`subtype`**: the field of the CLI's JSON result that says how the run ended (`success`, `error_max_turns`,
`error_max_budget_usd`). **PreToolUse hook**: a program Claude Code runs before a tool call; exit code 2 blocks the
call. **Managed settings**: settings the IT department deploys to the machine, which users and repositories cannot
override. **Shadow mode**: the AI reviewer reviews every pull request and its verdict is logged next to the human one,
but it gates nothing.

`starter/` is lab 7's solution, plus what this lab needs:

| File | What it holds |
|---|---|
| `fernbrook/fleet.py` | last Friday's fleet: every agent in the same checkout, `claude -p` with no cap, whatever is in the checkout committed on main at the end. Given and kept: `Task`, `TaskRun`, `load_backlog`, `git`, `scratch_repo` (minus one check), `run_agent`, `failure_of`, `changed_files`, `checks_pass`, the brief, `main`. TODO: `plan_waves`, `agent_command`, the worktrees, the verification, `merge`, `record`, `summary` |
| `fernbrook/review.py` | `ShadowReport`, `shadow_report`, `gate_mode`: stubs |
| `fernbrook/responder.py` | the CI first responder: its brief, `ResponderRun`, a `FileOutbox`, `reproduce`. TODO: `Responder.handle` |
| `fleet/.claude/settings.json`, `fleet/.claude/hooks/guard.py` | the organization's project settings, copied into every worktree: empty, and a hook that lets everything through |
| `fleet/managed-settings.example.json` | what the IT department would deploy on every machine: empty |
| `Config` | `fleet_*`, `responder_*`, `review_*`, `oncall_address`. The file tools of `fleet_tools` and `responder_tools` are scoped to the worktree (`Read(./**)`, `Edit(./**)`): a bare `Read` or `Edit` reaches every path you can |
| `data/fleet/` (in `ccdv-p/data/`, shared by all labs) | `backlog.json` (four tasks, each with the files it touches and its checks), `reviews.jsonl` (40 past PRs: the human verdict, the AI reviewer's findings; `data/generate_reviews.py` rebuilds it), `incidents/CI-0412.json` and its log |

The agents work **on this code base**: the fleet copies the lab folder's `fernbrook/`, `tests/` and `conftest.py`
into a scratch repository and gives every task a git worktree of it. The tests never call Claude Code: a fake
`claude` (`tests/fake_claude.py`) goes first on `PATH`, edits files as each test's plan says, and prints a JSON result
shaped like the real one. Git is real.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Decompose, isolate, cap

Every task in `backlog.json` declares the files it `touches`. That list is what makes a conflict predictable before
any agent starts.

- **Waves.** Two tasks that touch the same file never run at the same time. Put each task one wave after the last
  earlier task it shares a file with (wave 1 if there is none); a later wave starts from the main branch the earlier
  waves merged into. FB-304 adds a test to the file FB-302 creates and changes the module FB-303 changes: it waits.
  A task listed later never jumps ahead of an earlier one it conflicts with, even into a wave that has room.
- **A task whose predecessor did not merge does not run.** FB-304 is written against what FB-302 adds. If FB-302 ended
  `turn_limit`, an agent on FB-304 would edit a file that is not there and spend its budget on it: the status is
  `skipped`, with the id it waited for, and no agent starts. The chain goes on: whatever shares a file with a skipped
  task is skipped too.
- **A scratch repository, one worktree per task.** The fleet copies the code base into a new repository with no
  remote, and refuses to run inside a git checkout (yours, for a start), before it creates anything there. Each task gets `git worktree add -b
  fleet/<id>`: its own files and its own branch on one shared history. Create the worktrees one after the other, then
  start the agents in parallel.
- **A capped, headless command.** `claude -p` with `--output-format json`, a cheap `--model`, `--max-turns`,
  `--max-budget-usd`, an `--allowedTools` list without a shell, `--permission-mode dontAsk` (in print mode nobody is
  there to answer a prompt: what is not allowed is denied), `--setting-sources project` (the repository's settings,
  not the user's own), `--no-session-persistence`. The brief goes on stdin and names the files the task may change.

Traps:

- **Worktrees inside the checkout you are working in.** They show up as untracked files in it, and a careless
  `git add` commits them. Put them beside the repository.
- **`--bare` for a clean run.** It skips the hooks in settings files: the guard of step 3 would never run.
- **No cap because "it is a small task".** Without `--max-turns` an agent that loops pays for every loop; without
  `--max-budget-usd` nothing stops it before the invoice does. Both caps end the run with an error result: plan for it.
- **`--dangerously-skip-permissions` to stop the prompts.** The prompts stop because nothing is checked any more.
  `dontAsk` with an allowlist stops them too.
- **A bare `Edit` or `Read` in the allowlist.** It allows every path the user can write or read, `~/.ssh` included.
  Scope the file tools to the worktree (`Edit(./**)`), and deny the credential folders in the settings (`Read(~/.ssh/**)`).
  Do not deny all of `Read(~/**)`: the scratch repository is usually under your home, and the agents could not read
  their own worktree. Rule syntax for paths is Claude Code's, not something `claude --help` lists: check the
  permissions documentation for your version.
- **Agent code runs with your key.** After the agent, pytest runs the code it wrote on your machine. `checks_pass`
  starts it without any `ANTHROPIC_*` variable. The responder's own `Bash(python -m pytest *)` runs inside the agent's
  process, which needs the key, so that one still sees it: run unattended agents with a key that has a spend limit.

### Step 2 — Verify, then merge one branch at a time

An agent's last message says what it did. The fleet checks.

- **Read the result.** The JSON is on stdout even when the CLI exits 1. `subtype` says why a run ended: `success`,
  `error_max_turns`, `error_max_budget_usd`. A capped run may have left half an edit: it is not merged. Keep
  `num_turns`, `total_cost_usd`, `duration_ms` and `session_id` for the summary.
- **Scope.** The files the agent changed (`git status --porcelain`, new files included) must all be in the task's
  `touches`. A file outside it is `out_of_scope`, whatever the tests say: it is the next wave's conflict.
- **Checks.** Commit on the task's branch, then run the task's `check` with pytest in its worktree.
- **Merge.** In backlog order: rebase the branch on main, run the checks again (two green branches can be red
  together), then `git merge --ff-only`. A rebase that stops is aborted, the branch kept for a person: `conflict`.
- **Summary and telemetry.** One line per task (status, turns, cost, duration, tests), the totals, and one JSON line
  per task appended to `fleet-runs.jsonl`: what a dashboard and the next calibration read.

Traps:

- **Trusting the agent's summary.** It says "done, tests pass" whether or not it ran them.
- **A merge commit per branch.** It works, and nobody can read the history afterwards. Rebase and fast-forward give
  one line, one commit per task.
- **Resolving the conflict automatically.** A conflict means the decomposition was wrong or main moved: both are a
  person's call. Never `--force`, never `-X theirs`.

### Step 3 — Organization settings that hold whatever the prompt says

Write `fleet/.claude/settings.json`: `permissions.deny` rules (`Bash(git push *)`, `Bash(rm -rf *)`, `WebFetch`,
`Read(./.env)` and their kin) and a `PreToolUse` hook on `Bash` that runs `fleet/.claude/hooks/guard.py`. The
hook reads the tool call as JSON on stdin; exit code 2 blocks the call and its stderr goes back to Claude as the
reason. Block a force push in any spelling, a push to `main`, a push that names no branch, and `rm -r` outside the
working tree. Then `fleet/managed-settings.example.json`: what IT deploys to every machine
(`/etc/claude-code/managed-settings.json` on Linux, `/Library/Application Support/ClaudeCode/` on macOS,
`C:\Program Files\ClaudeCode\` on Windows), which users cannot override: `disableBypassPermissionsMode`, managed hooks
and permission rules only, an MCP server allowlist, and the telemetry variables in `env`.

The managed hook runs `python /etc/claude-code/hooks/guard.py`, and **that file does not exist until IT deploys it**:
copy `fleet/.claude/hooks/guard.py` there with the managed settings (same pipeline, same version). With
`allowManagedHooksOnly`, a managed hook whose script is missing makes every `Bash` call fail closed: nothing runs. It
points at an absolute path on purpose: a path under `$CLAUDE_PROJECT_DIR` would be a script the repository, and so
the agent, can rewrite. Adjust the path on Windows (`C:\Program Files\ClaudeCode\hooks\guard.py`).

"Any spelling" means the first word is not `git`: `env git push -f`, `command`, `sudo`, `time`, `nice`, `nohup`,
`xargs`, `exec`, `eval`, `timeout 5 ...`, a `VAR=value` prefix, a command in backticks or `$(...)`. And it means
words the shell fills in after the hook looked: any `$` or backtick in a `git` or `rm` command is blocked
(`CMD=push; git $CMD -f`, `git push origin $B`), so are `git -c alias.*` and a refspec with a glob. A `cd` that goes
home (a bare `cd`, `cd ~`, `cd $HOME`) moves where `rm -r` is resolved. And it fails closed: input that is not JSON,
not an object, a Bash call without a command, any exception, exits 2.

Traps:

- **Deny rules as the only guard.** They match the text of the command: `Bash(git push *)` does not match
  `git -C . push --force`, and `Bash(rm -rf *)` cannot tell `rm -rf build` from `rm -rf ..`. The hook parses.
- **A hook that fails open.** A command it cannot parse, an input it cannot read, an exception: blocked, not waved
  through. A Python traceback exits 1, and exit 1 is a non-blocking error: the command runs.
- **Blocking too much.** Each test also checks the safe twin: `git status`, `rm -rf build` inside the tree, the same
  commands behind `env`, `time` or `timeout`. A guard that blocks ordinary work gets switched off. Note which layer
  lets what through: the **hook** (tested on its own) lets `git push --dry-run origin fleet/FB-1` and `rm -rf build`
  pass, but the **deny rules** `Bash(git push *)` and `Bash(rm -rf *)` of `settings.json` still stop them, and deny
  rules win. In a real run, then, these two are denied: the hook is the second layer, for the spellings the rules do
  not match, and it must not be stricter than the rules need it to be.
- **An MCP allowlist by name.** `serverName` is a label anyone can reuse; allow servers by `serverUrl` or
  `serverCommand`.

### Step 4 — The reviewer earns its vote; the responder works alone

**Shadow mode.** `reviews.jsonl` holds 40 past PRs with the human verdict and the AI reviewer's findings. "Block" is
the positive class, the human verdict the reference. Compute agreement, precision and recall of "block", and the
false-block rate (of the PRs humans approved, the share the AI would block). With TP the PRs the AI would block and
the humans sent back, FP those it would block and the humans approved, FN those it would pass and the humans sent
back, TN those both passed: precision = TP / (TP + FP), recall = TP / (TP + FN), false-block rate = FP / (FP + TN),
agreement = (TP + TN) / all PRs. Day one: 8, 12, 2 and 18 give 40 %, 80 %, 40 % and 65 %. Reproduce day one first: blocking on any
finding gives 40 % false blocks. Then find the gate that would have held: block only on some severities, and the
other findings stay comments. `gate_mode` returns `blocking` only when the thresholds in `Config` hold on at least
`review_min_prs` PRs, and `advisory` with its reasons otherwise.

**The CI first responder.** `Responder.handle(incident)`: a scratch repository at the failing commit, one worktree,
one `claude -p` with the end of the log, the failing checks and its own caps (it may run `python -m pytest`, nothing
else in the shell). A checkpoint file records each stage, so a restart never pays for the agent twice and never
sends a second message: a restart that finds the outcome saved sends the message again, and the outbox, which names
each message by its key, drops it if it already went out. A crash after the scratch repository exists and before its
checkpoint is saved starts that stage again; it does not stop on "repo already exists". Then verify: an error result,
a cost over budget, no change, a change under `tests/` or to what runs the tests (`conftest.py`, `pytest.ini`), a
change anywhere outside `fernbrook/`, or checks that still fail escalate to `oncall_address` with the reason.
Otherwise the diff becomes a patch file and a message says where it is. Nothing is pushed, nothing is merged.

Traps:

- **Agreement as the headline.** 65 % agreement on day one hides 12 false blocks out of 30 approvals: most PRs are
  approved by everyone, so agreement flatters any reviewer that approves a lot.
- **Tuning the reviewer's prompt first.** The day-one problem is the gate, not the findings: they stay, as comments.
- **"Make the build green" as the brief.** The cheapest green build edits the test. Tests are the specification; a
  patch that touches them goes to a person. So does one that touches `pytest.ini` or a `conftest.py` to deselect the
  failing test: the check is on the paths, not only on `tests/`.
- **An unattended agent with nobody to tell.** Every ending, success or not, writes one message to the outbox.

### Check

```bash
uv run pytest labs/lab-08-agent-fleet/solution                 # 324 passed (the starter, once your steps work)
uv run pytest -m live labs/lab-08-agent-fleet/starter          # live: needs Claude Code and ANTHROPIC_API_KEY, about 1 cent
cd labs/lab-08-agent-fleet/starter                             # then, live (Claude Code and ANTHROPIC_API_KEY, about 1 cent):
uv run python -m fernbrook.fleet "$(mktemp -d)/fleet" FB-301 FB-302   # two tasks, in a scratch repository
uv run python -m fernbrook.review                              # offline: the shadow report, gate by gate
uv run python -m fernbrook.responder "$(mktemp -d)/ci" CI-0412      # live, about 1 cent: a patch, or an escalation
```

In PowerShell, `$(mktemp -d)` does not exist. Make the folder first:

```powershell
$work = Join-Path ([IO.Path]::GetTempPath()) "fleet-$(Get-Random)"
uv run python -m fernbrook.fleet "$work\fleet" FB-301 FB-302
uv run python -m fernbrook.responder "$work\ci" CI-0412
```

From inside the lab folder, `uv` finds `ccdv-p/.venv` by searching upwards through the parent folders; if it does not,
activate that venv first.

Give the fleet and the responder a work directory outside any git checkout: they refuse one inside. Then compare with
`solution/`. `fleet.py`, `responder.py`, `review.py` and `guard.py` open with the idea in a table: write yours before
you read them.

What the live runs showed when this lab was written (16 December 2026, Claude Code 2.1.350, Haiku 5.5):

| Run | Turns | Cost | What happened |
|---|---|---|---|
| fleet, FB-301 (type hints) | 6 | $0.0045 | merged: hints on `Telemetry.__init__`, `ticket_span` (`Iterator[Span]`), `tool_span`; `test_lab03.py` green before and after the rebase |
| fleet, FB-302 (breaker tests) | 4 | $0.0040 | merged: `tests/test_resilience.py`, three tests with a fake clock, green |
| the two together | 10 | $0.0085 | agents 16.9 s in total, 64 s wall clock: the rest is the checks, run twice per branch |
| hook: `git -C . push --force origin main`, `Bash` allowed | 2 | $0.0030 | blocked by `guard.py` (exit 2), listed in `permission_denials`; the deny rule `Bash(git push *)` did not match it; the agent said so and stopped |
| turn cap: `--max-turns 1` on an edit | 2 | $0.0008 | `subtype` `error_max_turns`, `is_error` true, exit code 1, the JSON on stdout, `errors: ["Reached maximum number of turns (1)"]`, no `result` |
| responder, CI-0412 | 6, then 5 | $0.0032, $0.0025 | patch `>` to `>=` in `record_failure`, `test_lab01.py` green with it; main untouched, no remote, one message |

- **The JSON result** (`--output-format json`) carried `type`, `subtype`, `is_error`, `result`, `num_turns`,
  `total_cost_usd`, `duration_ms`, `duration_api_ms`, `session_id`, `usage` (with cache reads and writes),
  `modelUsage` per model, `permission_denials`, `terminal_reason`, `stop_reason`. `num_turns` counts more than the
  cap: 2 for `--max-turns 1`.
- **Where the money goes.** Claude Code's own system prompt and tools are 21,000 to 25,000 tokens on every turn, mostly
  read from the cache from the second turn on. On Haiku 5.5 a turn costs well under a tenth of a cent; on a larger
  model, the same backlog costs an order of magnitude more for maintenance work that does not need it.
- **`--max-turns`** is accepted by 2.1.350 and documented in the CLI reference, but `claude --help` does not list it.
- **Agents report what they did not do.** The first responder run tried `cd ... && ls ... | grep`, which `dontAsk`
  denied (only `python -m pytest` was allowed), and the agent concluded that it could not run the tests at all. With
  the allowed command named in the brief, it still wrote "I could not run pytest" without trying once. A direct probe
  showed the allowlist rule `Bash(python -m pytest *)` works. The patch was proposed because the responder ran the
  checks itself, not because the agent said so.
- All the live runs for this lab cost about $0.025.

## Going further

- **Who reviews the reviewer.** The human verdict is the reference here, and humans miss things too. Add a
  `reverted_within_30_days` field to the PRs and count the AI's "false blocks" that were reverted later: some were
  right.
- **More than `Bash`.** On Windows, Claude Code can also run commands through a PowerShell tool; `Remove-Item
  -Recurse` walks past a hook that only matches `Bash`. And `git reset --hard`, `git clean -fdx` or `find . -delete` lose work
  without a push.
- **Event-driven for real.** Call the responder from the CI system on a failed nightly job, with the job's log, and
  post the outbox message to the on-call channel. Add a lease so that two failed jobs do not start two agents on the
  same incident (lab 7).
- **Telemetry from Claude Code itself.** With `CLAUDE_CODE_ENABLE_TELEMETRY=1` and an OTLP endpoint in the managed
  `env`, every session exports metrics such as `claude_code.cost.usage` and `claude_code.token.usage`. Compare them
  with `fleet-runs.jsonl`.
- **Claude Code's own worktrees.** `claude --worktree <name>` creates one per session under `.claude/worktrees/`;
  this lab builds them by hand to keep them out of the checkout and to control the merge.

## What the exam asks about this

Decomposing work for parallel agents so that conflicts are predictable (declared file sets, waves), isolating each
agent in its own worktree and branch; merge strategy (rebase, re-verify, fast-forward; stop on conflict, never force)
and fleet telemetry (turns, cost, duration, outcome per task); verifying agent output instead of trusting it (scope,
tests); calibrating an AI code reviewer in shadow mode against human review (precision, recall, false-block rate,
agreement and its limits) before it gates anything, and gating on severity; unattended, event-driven runs: headless
mode, JSON output, turn and budget caps, checkpoints, notification and escalation, never pushing; organization-wide
configuration: managed settings and their precedence, permission deny rules and their limits, PreToolUse hooks, MCP
server allowlists, telemetry.
