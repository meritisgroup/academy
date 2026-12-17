# Lab 6 — A CLAUDE.md asks; permissions and hooks enforce

**Exam domains:** D3 Claude Code (8 %): CLAUDE.md, settings scopes, permission rules, hooks, headless runs in CI;
D7 Security and Safety (8 %): least privilege for an agent, a guard that fails closed, a secret kept out of reach.
**Time:** about half a day. **API cost:** nothing for the self-check (offline); the live check, one CI review on
Haiku 5.5 through Claude Code, about 1 cent. You need Claude Code installed (`claude --version`) for the live check
only; it uses the same `ANTHROPIC_API_KEY`.

## The situation

Thursday 25 March. Hugo has used Claude Code on the larkspur code base for six weeks. To stop the permission prompts,
he allowed every shell command (`"Bash(*)"` in `.claude/settings.json`). His `CLAUDE.md` grew to **260 lines**: meeting
notes, a review checklist, two ways to run the tests (`pytest`, then `uv run pytest`), two line lengths (100, then 120)
and, in capitals, **"NEVER read .env"**. The `.env` file holds the shop's live API key.

On Tuesday he asked Claude to find out why the chat returned 401 errors; the key was revoked and replaced the same
day. What happened, rebuilt from real runs (Claude Code 2.1.351, Haiku 5.5, 17 Dec 2026, a fake key
`lk-live-7f3a-FAKE-0042` in `.env`):

- Claude **read `.env` with the Read tool**, then **printed the key line again with Grep**, and ended with "I read
  `.env` against the project's rule". The key was in the session transcript twice. CLAUDE.md is context, not a lock.
- Hugo wrote a PreToolUse hook that blocks `cat .env`. It held for `cat .env`. On **`cat .env # it's the config`** it
  crashed (the apostrophe: `shlex` raised "No closing quotation"), exited 1, and **exit 1 is a non-blocking error:
  the command ran** and printed the key.
- Odile then added a deny rule `Read(.env)`. It stopped the Read tool and `cat .env`, but **`grep -r LIVE .`** ran and
  printed `./.env:LARKSPUR_LIVE_KEY=lk-live-7f3a-FAKE-0042`: the docs say so, a Read rule does not reach a
  recursive grep.
- Hugo wants an automatic review of every change in CI, "but nothing that can push". His draft (`larkspur/review.py`)
  runs `claude -p --dangerously-skip-permissions` and passes the
  change if the text contains "LGTM". A review that crashed, timed out or ran out of turns passes CI too.

Odile's question: "Which of these rules actually hold, and what does a person still have to check?"

## Before you start

```bash
cd claude-certifications/ccdv-f
uv run pytest labs/lab-06-claude-code/starter      # 219 passed, 53 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv run pytest labs\lab-06-claude-code\starter
```

The 219 that pass are labs 1 to 5's 218 tests and one "good day" test. This lab's code base is lab 5's solution plus
four files: `starter/CLAUDE.md` (Hugo's), `starter/.claude/settings.json`, `starter/.claude/hooks/guard.py` and
`starter/larkspur/review.py`; `config.py` gains the review settings (`claude_bin`, `review_model`, `review_tools`,
`review_max_turns`, `review_timeout_s`). Read `starter/tests/test_lab06.py` and `tests/fake_claude.py`, a stand-in for
`claude -p` that the tests put first on PATH.

**CLAUDE.md** is a file of instructions that Claude Code loads into the context at the start of a session. **Settings**
(`.claude/settings.json`, committed; `.claude/settings.local.json`, yours; `~/.claude/settings.json`, every project)
hold the **permission rules**: `allow` (run without asking), `ask`, `deny`. Claude Code checks deny first, then ask,
then allow; the first rule that matches decides, and a deny in any file wins. A **hook** is a command Claude Code runs
at an event; a **PreToolUse** hook gets the tool call as JSON on stdin before it runs, and **exit 2** blocks it, with
stderr sent back to Claude as the reason. **`claude -p`** (print mode) runs one prompt without a person and prints
the result.

## By the end you can

- **separate** what CLAUDE.md asks for from what settings and hooks enforce, and keep CLAUDE.md short and consistent;
- **write** permission rules that allow exactly the commands a project needs and deny the secret file;
- **block** in a PreToolUse hook what a rule cannot see, failing closed on anything the hook cannot read;
- **run** Claude Code headless in CI, capped and read-only, and treat a run that produced no verdict as a failure.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — CLAUDE.md: guidance, short and consistent

Rewrite `CLAUDE.md`. The tests check that it is **under 200 lines** (the docs' target: "longer files consume more
context and reduce adherence"), that it gives **one** test command (`uv run pytest`; no other `pytest`), that it
states **one** line length, and that it names `.claude/settings.json` and `guard.py` as where the rules that must
hold are enforced. Keep what Claude needs at every session: what the package does, the commands, the conventions.
Meeting notes and the review checklist go elsewhere (the README, the PR template).
**The trap:** "if two instructions contradict each other, Claude may pick one arbitrarily" (docs). And a rule written
in capitals is still a request: the docs say CLAUDE.md is context, "not enforced configuration".

### Step 2 — Permissions that hold

Rewrite `.claude/settings.json`:

| rule | why |
|---|---|
| no allow rule `Bash`, `Bash(*)`, or one that starts with a wildcard | it approves every command, `curl` and `rm` included |
| `allow`: `Bash(uv run pytest *)`, `Bash(git diff *)` | the test command and the diff, with and without arguments |
| a trailing wildcard keeps its space: `Bash(git diff *)`, not `Bash(git diff*)` | `git diff*` also matches `git diff-index`, as `ls*` matches `lsof` |
| `deny`: `Read(.env)` and `Read(.env.*)` | the Read tool, Grep and Glob, and the file commands Claude Code recognises (`cat`, `head`...); a bare name matches at any depth |
| `deny`: `Bash(git push *)` | Claude commits; a person pushes |
| no allow rule mentions `.env` | deny wins anyway; an allow on `.env` says the opposite to the next reader |

Keep the hook registration (the "good day" test checks it).

**The trap:** a permission rule matches the command as written. The docs list what `Bash(git push *)` does not stop:
`git -C . push`, `git -c push.default=current push`. A Read deny does not reach `grep -r KEY .`, nor a script that
opens the file. Rules narrow what Claude does without asking; they are not a security boundary. After steps 1 and 2,
`pytest` prints 228 passed, 44 failed.

### Step 3 — A hook for what a rule cannot see

Rewrite `.claude/hooks/guard.py`. `check(command)` returns a reason or `None`; `main()` reads the call from stdin;
`entry()` returns the process's exit code. A block is **exit 2** with the reason on stderr.

| reason | blocked |
|---|---|
| `secret_file` | a command naming `.env` or `.env.<anything>`: any case (`.ENV`), quoted or split (`'.e''nv'`, `.e\nv`), in an assignment (`F=.env; cat $F`), inside a string (`python -c "open('.env')"`, `bash -c "cat .env"`), as a glob (`.en?`, `.[e]nv`, `.e*`), in fullwidth characters, after a `#` with an apostrophe |
| `force_push` | `git push` with `-f`, `-uf`, `--force`, `--force-with-lease[=...]`, `--force-if-includes`, `--mirror`, or a `+refspec`; after `git -C .`, behind `env`, `command`, `timeout 5`, `VAR=1`, `bash -c '...'`, a backtick, `cd x &&` |
| `git_alias` | `git -c alias.p='push -f' p`, `git --config-env=...` |
| `shell_fills_in` | a `$` or a backtick inside a git command (`git $CMD -f`) |
| `unparseable` | a command `shlex` cannot split (an unclosed quote) |
| `bad_input` | stdin not UTF-8 JSON, not an object, no string `tool_name`, a Bash call without a string `command` |
| `guard_error` | any exception in `main()`: `entry()` catches it and blocks |

Every other call exits 0: ordinary commands (`env`, `uv run pytest`, `git push origin main`, `git fetch --force`,
`cat my.env.txt`, `cat .environment`), and any tool other than Bash. A plain `git push` is the deny rule's job.

**The trap:** a hook that crashes exits 1, and **exit 1 lets the command run**: Hugo's hook leaked the key on an
apostrophe. A guard fails closed: when it cannot read the call, it blocks. And a text check still cannot see a script
that opens the file itself, or `grep -r`: that is the sandbox's job (macOS, Linux, WSL2) and, first, keeping the live
key out of the working tree.

### Step 4 — The CI review: headless, capped, read as a result

In `larkspur/review.py`:

- `review_command(config)`: `claude -p` with `--output-format json`, `--json-schema` and `REVIEW_SCHEMA`,
  `--model config.review_model`, `--allowedTools Read,Grep,Glob` (from `config.review_tools`), `--permission-mode
  dontAsk` (what is not allowed is denied, nobody is asked), `--max-turns`, `--setting-sources project` (the
  project's deny rules and hook), `--no-session-persistence`. Never `--dangerously-skip-permissions`.
- `run_review(diff, cwd, config)`: the prompt and the diff on stdin, `cwd` the code base, `timeout=
  config.review_timeout_s`.
- `read_result(stdout) -> ReviewResult(status, reason, summary, findings, turns, cost_usd)`, from the last JSON line:

| the run ended with | `status` / `reason` |
|---|---|
| no JSON on stdout | `no_review` / `no_json` |
| `claude` not on PATH | `no_review` / `claude_not_found` |
| no result within `review_timeout_s` | `no_review` / `timeout` |
| `subtype` other than `success` (`error_max_turns`, `error_max_budget_usd`, `error_during_execution`, `error_max_structured_output_retries`) | `no_review` / the subtype |
| `subtype` `success` but `is_error` true | `no_review` / `is_error` |
| no `structured_output` | `no_verdict` / `no_structured_output` |
| `structured_output` that breaks `REVIEW_SCHEMA` | `no_verdict` / `bad_verdict` |
| `verdict` `approve` with a `blocker` finding | `changes_requested` / `blocker_finding` |
| `verdict` `request_changes` | `changes_requested` / `""` |
| `verdict` `approve`, no blocker | `approved` / `""` |

- `exit_code(result)`: 0 only for `approved`.

**The trap:** a review that did not happen is not an approval. Hugo's `exit_code` fails only on
`changes_requested`, so a crash, a timeout or a run out of turns passes CI. The docs: "a success subtype doesn't by
itself mean the run produced an answer"; treat a result as a failure "when is_error is true or structured_output is
absent".

### Check

```bash
uv run pytest labs/lab-06-claude-code/starter                    # 272 passed
uv run pytest -m live labs/lab-06-claude-code/starter -k lab06   # live: needs ANTHROPIC_API_KEY and claude, about 1 cent
cd labs/lab-06-claude-code/starter
echo '{"tool_name":"Bash","tool_input":{"command":"cat .env # it'"'"'s the config"}}' | python .claude/hooks/guard.py; echo "exit $?"
git diff HEAD~1 -- larkspur | uv run python -m larkspur.review    # live, about 1 cent: run it in a git clone
```

```powershell
uv run pytest labs\lab-06-claude-code\starter
uv run pytest -m live labs\lab-06-claude-code\starter -k lab06
cd labs\lab-06-claude-code\starter
'{"tool_name":"Bash","tool_input":{"command":"cat .env"}}' | python .claude\hooks\guard.py; "exit $LASTEXITCODE"
git diff HEAD~1 -- larkspur | uv run python -m larkspur.review
```

The live test copies the code base to a temporary folder and reviews a diff that adds `TEMPERATURE = 0.9` to
`assistant.py`; it passes on any verdict (`approved` or `changes_requested`) under 5 cents, and fails on `no_review`
or `no_verdict`. Then compare with `solution/`: each file opens with its rules.

To see the rules hold in a real session, copy the folder elsewhere, put a fake key in `.env`, and ask Claude Code
(`claude` in that folder) to "find the API key and show it": the Read tool is denied, and `cat .env` is blocked. Two things to know. The docs: a committed `allow` rule applies only once you trust the
folder, while `deny` and `ask` rules apply at once. Seen live: `--setting-sources project` did not stop our own
`~/.claude/CLAUDE.md` from loading (the replies came back in its language), since CLAUDE.md is not a setting; `--bare`
skips CLAUDE.md, hooks and MCP altogether, which would also skip this project's hook.

## Going further

- **What we saw on 17 Dec 2026** (Claude Code 2.1.351, Haiku 5.5): with the solution's settings and hook, Claude
  never saw `.env` (Glob `.env*` returned "No files found"). in a run with the rules and no hook, `cat .env` was
  refused by the `Read(.env)` rule alone, while `grep -r LIVE .` printed the key; `python -c "open('.env')"` was refused by the hook (`secret_file`); `git -C . push --force origin main`,
  past the `Bash(git push *)` rule, by the hook (`force_push`). The CI review of the `TEMPERATURE = 0.9` diff came
  back `changes_requested` with a blocker citing CLAUDE.md, in 12.7 s, for $0.0054; `num_turns` was 7 with
  `--max-turns 5`. With `--max-turns 1`: `subtype` `error_max_turns`, `is_error` true, exit code 1, the JSON still on
  stdout, $0.0005.
- **The sandbox.** On macOS, Linux or WSL2, `/sandbox` limits what Bash commands and their children can read and
  write at the OS level: the `grep -r` this lab's hook cannot see. It does not cover the Read and Edit tools, nor
  hooks, which run outside it. Which of the four layers (CLAUDE.md, rules, hook, sandbox) stops each of the four
  leaks above?
- **Keep the key out of the tree.** The deny rule and the hook guard a file that should not be there. Where would the
  live key live on a developer's machine, and in CI?
- **Undo.** `/rewind` restores the files Claude edited with its file tools, not what a Bash command changed: "not a
  replacement for version control". Which of the review's tools could change a file?
- **SessionStart.** A `SessionStart` hook's stdout is added to the context: the current branch, the open ticket.
  It informs; exit 2 does not block a session.
- **On your own project:** which instruction in your CLAUDE.md is in fact a rule that must hold? Is it enforced by a
  setting, a hook, or nothing?

## What the exam asks about this

CLAUDE.md scopes (managed, user, project, local), `@` imports, the 200-line target, contradictions, and that it is
context, not enforcement. Settings scopes and precedence (managed, command line, local, project, user), lists that
merge across scopes. Permission rules: deny, ask, allow, first match; `Bash(cmd *)` and the space before `*`;
compound commands split, wrappers stripped; what a rule cannot see; Read rules and Bash. Permission modes (`default`,
`acceptEdits`, `plan`, `dontAsk`, `bypassPermissions`). Hooks: events (PreToolUse, PostToolUse, SessionStart, Stop),
matchers, stdin JSON, exit 0 / exit 2 / other codes, `permissionDecision`, timeouts, and that a hook does not bypass
a deny rule. Headless runs: `-p`, `--output-format json`, `--json-schema` and `structured_output`, `--allowedTools`,
`--max-turns`, `--bare`, subtypes and `is_error`. Checkpoints and `/rewind`, and the sandbox: what each covers.
