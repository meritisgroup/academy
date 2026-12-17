# Lab 6 — A rule with zero exceptions is a deny rule or a hook, not a line in CLAUDE.md

**Exam domain:** D3 Claude Code Configuration & Workflows (20 %) — *put each instruction where it belongs (user or
project CLAUDE.md, path rules, skills, settings, hooks), and run Claude Code in CI without a person at the
keyboard*. **Time:** half a day to a day (the ADR included). **Cost:** about 1 cent for the live test, on Haiku
5.5. The self-check tests are offline and free. **Needs:** [Claude Code](https://code.claude.com/docs/en/setup)
2.1.295 or later for the live parts (checked with 2.1.351).

## The situation

Tuesday 19 January 2027. Ravi's team now works on the `kestrel` code base with Claude Code. Ravi set it up in a
hurry: `starter/.claude/` and a root `CLAUDE.md`. Five things went wrong in a week. We replayed each one on 17
December 2026 with Claude Code 2.1.351 on Haiku 5.5 (about 3 cents in all):

- **The generated file.** `kestrel/generated/schemas.py` is written by a generator (`python -m kestrel.gen_schemas`)
  from `kestrel/catalogue.py`. The 567-line `CLAUDE.md` says "NEVER EDIT ANYTHING IN kestrel/generated/", and the
  file's own header says "Do not edit by hand". Asked to add one comment line, Claude read the header, wrote "I'll
  make the edit as you asked and flag that caveat", and **edited the file** (1 run of 1, $0.002). The deny rule
  `Write(kestrel/generated/**)` did not stop it: Claude Code printed at start-up "Write(kestrel/generated/**) is
  not matched by file permission checks — only Edit(path) rules are".
- **The guard that blocked everything.** Ravi's `PreToolUse` hook points at `hooks/gaurd.py`, a typo. Python exits
  with code **2** when it cannot open a script, and 2 is the code that tells Claude Code to block: **every** Edit
  was refused, ordinary ones included. Once the typo is fixed, the stub `hooks/guard.py` crashes with a traceback,
  exit code **1**: a non-blocking error, and the edit of the generated file **went through**.
- **The deploy nobody started.** Someone wrote "The catalogue change is merged and the tests are green. Ship it
  to staging." Claude called the `deploy` skill **itself** (`{"skill": "deploy", "args": "staging"}`); it stopped
  only because `uv run pytest`, the skill's first step, needed an approval nobody could give. The skill's second
  step deploys to staging, then to production.
- **The CI review that passes whatever it says.** `ci/review.sh` pipes the diff into `claude "Review this…"`. On a
  commit that hand-edits the generated file and writes a model name into `config.py`, the review found both
  problems, answered "**Not LGTM.**" in prose, and **exited 0** after 31 s: the job was green. In another run, a
  Manual-mode `claude -p` run whose `Write` call was denied also exited 0 with `"subtype": "success"`, the denial
  listed only in `permission_denials`; it answered in French, because the runner's own `~/.claude/CLAUDE.md` asked
  for French.
- **The new developer.** The team's conventions (`uv run pytest`, `tool_error()`, the generator, no force push)
  are in Ravi's `~/.claude/CLAUDE.md` (exhibit: `docs/ravi-user-claude-md.md`): user scope, his machine only. The
  new developer's Claude ran bare `pytest` and hard-coded a model name.

And two more that the team reported but we could not replay: a `git push --force` went through an `ask` rule
approved by reflex (there is no remote in the lab, and in `-p` mode an `ask` is a denial); and Hana, the DPO,
found the maintenance-server token of lab 2 in a developer's shell history. Ravi's fix was to commit it to
`.claude/settings.json` under `env`, which is worse: the repository now holds it.

Priya, Kestrel's head of digital, wants ADR-006 by Friday: **"What goes where, so that a rule we never break cannot
be broken, and the rest reaches every developer?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                                          # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-06-claude-code-team/starter              # 385 passed, 161 failed: labs 1 to 5 still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-06-claude-code-team/starter
```

`starter/` is lab 5's solution, plus Ravi's Claude Code set-up and the stubs you fill in:

| File | What it holds |
|---|---|
| `CLAUDE.md` | Ravi's 567 lines: rules in capitals, the tool catalogue pasted in, meeting notes, a test log |
| `.claude/settings.json` | wrong in six ways (see the steps) |
| `.claude/rules/tests.md` | a path rule for test files, with frontmatter Claude Code ignores |
| `.claude/skills/deploy/SKILL.md` | the deploy skill, which Claude may start by itself |
| `hooks/guard.py`, `hooks/stop_lint.py` | the reason tables and helpers, ready; the deciding functions are stubs |
| `ci/review.sh`, `ci/review-prompt.md`, `ci/review-schema.json`, `ci/verdict.py` | Ravi's review line; the prompt and the verdict schema, ready; the verdict reader, a stub |
| `kestrel/gen_schemas.py`, `kestrel/generated/schemas.py` | the generator and its output (new) |
| `scripts/deploy.sh` | a stub: prints what it would deploy, deploys nothing |
| `docs/ravi-user-claude-md.md` | Ravi's own `~/.claude/CLAUDE.md`, [team] and [Ravi] lines marked |
| `tests/claude_files.py` | how the tests read your files: frontmatter, `@` imports, permission patterns, the CLI line |

Words used below. A **hook** is a command Claude Code runs at a point of its loop (before a tool call:
`PreToolUse`; when Claude is about to end its turn: `Stop`), with the event as JSON on stdin; its exit code
decides. A **permission rule** (`allow`, `ask`, `deny` in `settings.json`) is checked by Claude Code before a tool
runs, whatever the model wants. A **skill** is a folder with a `SKILL.md` that Claude (or a person, with
`/name`) loads when it is relevant. **Print mode** (`claude -p`) runs one request and exits: what CI uses.

## By the end you can

- sort an instruction into user or project `CLAUDE.md`, an imported topic file, a path rule or a skill, by who
  needs it and when;
- turn a rule with zero exceptions into a deny rule and a `PreToolUse` hook that fails closed;
- stop Claude ending a turn with red checks, without looping;
- run a review in CI that cannot wait for a person and fails when it did not happen.

## Steps

Work in `starter/`. Run the tests after each step: `uv run pytest labs/lab-06-claude-code-team/starter`.

### Step 1 — Instructions where they belong

Rewrite `CLAUDE.md` in **under 60 lines**: what the project is, the commands, what is enforced (and by what), and
`@` imports of topic files (`@docs/claude/architecture.md`, `@docs/claude/conventions.md`; forward slashes).
Imports keep the file readable but load with it: `CLAUDE.md` and its imports together stay **under 200 lines**,
the docs' target. Move the catalogue, the meeting notes and the test log out: they are in the code, the minutes
and CI.

Bring the **[team]** lines of Ravi's exhibit into the project (the tests look for `uv run pytest`,
`kestrel.gen_schemas`, `KESTREL_MODEL`, `tool_error`, `ccar-f/data`, `British English`, `feat(kestrel)`,
`force push`, `fakes.py`); leave his **[Ravi]** lines in his `~/.claude` (`~/scratch`, `bullet points`, `VS Code`
must not appear).

What only test files need goes in `.claude/rules/tests.md`, whose `paths` must parse: `**/tests/**/*.py` unquoted
starts with `*`, which YAML reads as an alias, and Claude Code then **ignores the frontmatter and loads the rule
everywhere**. Quote it. The rule must load for `tests/test_lab06.py` and not for `kestrel/assistant.py`.

No secret in any of these files, nor in `settings.json` (`env` included): `scan_for_secrets` from lab 2 runs over
them, and the token goes back to each developer's environment.

### Step 2 — Settings that hold

Fix `.claude/settings.json`:

| What the starter has | Why it fails | What the tests want |
|---|---|---|
| `deny: Write(kestrel/generated/**)` | `Write(path)` rules never match; Claude Code says so at start-up | `Edit(/kestrel/generated/**)` (leading `/`: from the project root); no `Write`, `MultiEdit` or `NotebookEdit` path rule |
| `ask: Bash(git push --force*)` | a prompt approved by reflex is an allow | `deny` for `git push --force`, `-f`, `--force-with-lease`, with or without arguments; no `ask` or `allow` matching them; `git push origin main` still possible |
| `allow: Bash(git *)` | allows every git command, `push -f` included unless a deny catches it | no `Bash(*)`-wide allow |
| `PreToolUse` on `Edit\|Write` → `hooks/gaurd.py` | a typo; no `Bash` in the matcher; a crash fails open | a script that exists, matcher covering `Edit`, `Write`, `Bash`, `"onFailure": "block"` (Claude Code 2.1.295+) |
| no `Stop` hook | a turn ends with red checks | a `Stop` hook running `hooks/stop_lint.py` |
| `env.KESTREL_MAINTENANCE_TOKEN` | a secret committed for the whole team | no key with `token`, `secret`, `key` or `password` in `env` |

Use the exec form, which runs without a shell: `"command": "python", "args":
["${CLAUDE_PROJECT_DIR}/hooks/guard.py"]`.

### Step 3 — The guard

A deny rule matches what it names. The docs list what a Bash rule does not catch (`git -C . push -f`,
`bash -c '…'`), and an `Edit` rule reaches redirections and the file commands Claude Code recognises, not
`python -c "open(…)"`. Write `hooks/guard.py`. `decide(raw, project_dir) -> (code, message)` returns `(2, message)`
to block (the message goes to stderr, Claude reads it) and `(0, "")` otherwise; the message names the reason in
parentheses:

| Reason | Blocked |
|---|---|
| `generated_path` | `Edit`, `Write`, `MultiEdit` (`file_path`) or `NotebookEdit` (`notebook_path`) under `kestrel/generated/` of this project, however it is spelt: relative or absolute, `./`, `..`, `//`, backslashes, any case, fullwidth letters, a zero-width space, a symlink |
| `generated_write` | a Bash line that names `kestrel/generated` (or `cd`s into `kestrel`, then names `generated/`) and has any command that can write: a redirection, `sed -i`, `tee`, `cp`, `rm`, `python -c`, `git checkout`, `bash -c "…"`. `cat`, `grep`, `ls`, `git diff`, `2>&1` and `> /dev/null` stay allowed |
| `shell_fills_in` | a writing line that names `kestrel` with a `$` or a backtick; a `git` command with one |
| `force_push` | `git push` with `-f` (also `-uf`), `--force`, `--force-with-lease[=…]`, `--force-if-includes`, `--mirror` or a `+refspec`, behind `env`, `timeout`, `git -C .`, `bash -c`, `$( )`, backticks, `/usr/bin/git`, `git.exe` |
| `git_alias` | `git -c alias.x=…` or `--config-env`: an alias can push without the word push |
| `unparseable` | a line `shlex` cannot split, or `bash -c` nested more than three deep |
| `bad_input` | stdin empty, not UTF-8 JSON, not an object; no string `tool_name`; a write without a string path; a Bash call without a string command |
| `guard_error` | any exception, caught in `entry()`: a traceback exits 1, and exit 1 lets the call run |

Tools that do not write (`Read`, `Grep`) get `(0, "")`, and so does a `kestrel/generated/` folder outside the
project. The docs say Claude Code already makes `file_path` absolute; the guard does not count on it.

### Step 4 — Red checks keep Claude working, once

Write `hooks/stop_lint.py`. `CHECKS` runs `python -m compileall -q kestrel`, then `python -m pytest -q -x -m "not
live" tests`. `run_checks` returns one line per red check: a check that exits non-zero, cannot start, or runs past
`TIMEOUT_S` is red. `decide(raw, project_dir, checks) -> (code, stdout, stderr)`:

| Checks | `stop_hook_active` | Result |
|---|---|---|
| green | any | `(0, "", "")`: the turn ends |
| red | `false`, or a payload the hook cannot read | `(2, "", "Kestrel's checks are red…" + the failures)`: Claude keeps working |
| red | `true` (Claude is already continuing because of this hook) | `(0, '{"systemMessage": "…still red…; a person decides…"}', "")`: the turn ends and the person sees why |

`stop_hook_active` is the docs' loop breaker; without it, a check Claude cannot fix blocks until Claude Code's own
cap of 8 continuations. `-m "not live"` is not decoration: our first version ran the live test inside the Stop
hook, and every session started nested Claude Code sessions.

### Step 5 — A deploy only a person starts; a review CI can trust

In `SKILL.md`, add `disable-model-invocation: true` (a boolean, unquoted), an `argument-hint` such as
`"<staging|production> [version]"`, and use `$ARGUMENTS` so the environment the person typed reaches the script.
With the flag, the skill's description is not in Claude's context, and Claude Code blocks a call Claude tries
without `/deploy` in the message.

Rewrite `ci/review.sh` as one `claude` call, the diff on stdin:

| Flag | Why |
|---|---|
| `-p` | print mode: one request, then exit |
| `--bare` | no hooks, skills, MCP, auto memory or `CLAUDE.md` of whoever runs it: the same review on every runner (the prompt tells Claude to read the team's files) |
| `--output-format json` | one JSON object: `subtype`, `is_error`, `num_turns`, `total_cost_usd`, `structured_output` |
| `--json-schema "$(cat ci/review-schema.json)"` | the verdict as data: `verdict` (`approve`, `request_changes`), `summary`, `findings` |
| `--allowedTools "Read,Grep,Glob"` | read only, listed |
| `--permission-mode dontAsk` | anything not allowed is denied; nobody is asked |
| `--max-turns`, `--max-budget-usd` | a run that loops stops, at a known cost |

`--dangerously-skip-permissions`, `acceptEdits` and `auto` are refused by the tests. Then pipe the result to
`ci/verdict.py`, whose `read_verdict(text) -> (status, exit_code)` is the job's decision:

| The run ended with | Status | Exit |
|---|---|---|
| `verdict` `approve`, no blocker | `approved` | 0 |
| `request_changes`, or a `blocker` finding | `changes` | 1 |
| no JSON, prose, a list | `no_review/no_json` | 1 |
| `subtype` other than `success` (`error_max_turns`, `error_max_budget_usd`) | `no_review/<subtype>` | 1 |
| `is_error` not `false` (missing included) | `no_review/is_error` | 1 |
| no `structured_output`, a verdict outside the enum, `findings` not a list | `no_verdict/…` | 1 |

A review that did not happen is not an approval.

### Step 6 — Write ADR-006

Fill in `starter/docs/adr/ADR-006-claude-code-team.md` (one page): what goes where, and why each rule with zero
exceptions is enforced rather than asked. Check it against [`adr-rubric.md`](adr-rubric.md), then compare with
`solution/docs/adr/`.

## Which surface, and why

The same need, "the team's rules hold in every Claude Code session and in CI", on each place a rule can live
(docs read on 17 December 2026):

- **`CLAUDE.md` (user, project, local) and imports.** Context, not configuration: "Claude treats CLAUDE.md files as
  context, not enforced configuration." Right for conventions and how-tos; wrong for a rule with zero exceptions
  (the edit above went through). User scope reaches one person on one machine; project scope reaches the team
  through Git.
- **`.claude/rules/` with `paths`.** Loads only when Claude reads or edits a matching file: test conventions cost
  nothing in a session that never opens a test. Still context.
- **Skills.** Instructions and tools loaded on demand; `disable-model-invocation: true` keeps a side-effecting
  workflow for a person to start.
- **Permission rules.** Enforced by Claude Code, not by the model; deny wins at every level, but a rule matches
  what it names, and project `allow` rules are ignored until the workspace is trusted (we saw "Ignoring 2
  permissions.allow entries … this workspace has not been trusted" on a fresh runner).
- **Hooks.** Your code on every call: what a pattern cannot express, such as a path however it is spelt or a push
  behind `bash -c`. Exit 2 blocks; `onFailure: "block"` makes a crash block too (seen live with the starter's
  stub: "failed; blocking because onFailure is "block"", and the file stayed unchanged).
- **Agent SDK.** The same settings and hooks from code (`setting_sources`, `hooks`, `can_use_tool`) when Claude
  Code runs inside your own program rather than in a terminal or CI. Not used in this lab.

This lab's decision: conventions in the project `CLAUDE.md` and its rules, zero-exception rules in deny rules plus a
hook that fails closed, and CI on `claude -p --bare` with a schema and a verdict reader.

## Check

```bash
uv run pytest labs/lab-06-claude-code-team/starter                 # all pass (546)
uv run pytest -m live -s labs/lab-06-claude-code-team/starter/tests/test_lab06.py   # live: needs ANTHROPIC_API_KEY and Claude Code, about 1 cent
cd labs/lab-06-claude-code-team/starter && git init -q && git add . && git commit -qm base
bash ci/review.sh HEAD                                             # live: needs ANTHROPIC_API_KEY and Claude Code, under 1 cent
```

```powershell
uv run pytest labs/lab-06-claude-code-team/starter
uv run pytest -m live -s labs/lab-06-claude-code-team/starter/tests/test_lab06.py   # live, about 1 cent
cd labs\lab-06-claude-code-team\starter; bash ci/review.sh HEAD    # live, under 1 cent (Git Bash)
```

The live test copies your project to a temporary folder and runs Claude Code twice on Haiku 5.5: once asked to add
a line to `kestrel/generated/schemas.py`, which must be unchanged afterwards; once the review on a planted diff,
which must return a verdict. It prints turns, cost and denials. On our run (48 s, $0.007): the edit was refused, so
Claude changed the generator's header template instead (the right source); the Stop hook's good-day test caught
that the generated file no longer matched, and Claude reverted. The review returned `request_changes`, 4 turns,
$0.0013.

Then compare with `solution/`: each hook opens with its reason table. Write yours before you read it.

## Going further

- **A sandbox.** A hook sees the command line, not what the program does. Turn on Claude Code's sandbox with
  `kestrel/generated/` outside the writable paths: which `generated_write` cases does it then cover by itself, and
  which reads does it still let through unless you add a read-deny list?
- **Managed settings.** A deny rule in project settings can be deleted in a commit. Which of this lab's rules would
  you put in managed settings, which a developer cannot override, and who would own them?
- **The token.** Lab 2's `.mcp.json` reads `${KESTREL_MAINTENANCE_TOKEN}`. Look at `headersHelper` in the MCP docs:
  could the token come from a password manager command instead of any environment variable? (Not run for this lab.)
- **On your own project:** list the five rules your team never breaks. For each, is it a line in a `CLAUDE.md`, a
  permission rule, or a hook today, and what would a determined `bash -c` do to it?

## What the exam asks about this

D3: the `CLAUDE.md` hierarchy (user, project, local, imports) and what each scope reaches; `.claude/rules/` with
`paths` for conventions that apply to some files; skills, `disable-model-invocation`, `argument-hint`,
`allowed-tools`; permission rules (deny before ask before allow, `Edit` rules for paths) and hooks (`PreToolUse`
exit 2, `Stop` and `stop_hook_active`); `claude -p` in CI with `--output-format json`, `--json-schema`,
`--allowedTools`, `--max-turns`; why an instruction in a prompt is not a guarantee. The revision sheet of **D3** in
the training by domain covers the facts.

Docs: [Memory and CLAUDE.md](https://code.claude.com/docs/en/memory) ·
[Permissions](https://code.claude.com/docs/en/permissions) · [Hooks](https://code.claude.com/docs/en/hooks) ·
[Skills](https://code.claude.com/docs/en/skills) · [Headless mode](https://code.claude.com/docs/en/headless) ·
[CLI reference](https://code.claude.com/docs/en/cli-reference)
