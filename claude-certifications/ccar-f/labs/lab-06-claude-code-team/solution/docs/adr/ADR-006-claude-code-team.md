# ADR-006 — What goes where in the team's Claude Code set-up

- **Status:** accepted
- **Date:** 2027-01-22
- **Decider:** Priya Raman, head of digital, Kestrel Housing
- **Author:** Meritis architect, with Ravi Menon (lead developer) and Hana Sato (DPO)

> "What goes where, so that a rule we never break cannot be broken, and the rest reaches every developer?"

## Context

The team has used Claude Code on `kestrel` for two weeks. Replayed on Claude Code 2.1.351 with Haiku 5.5 (about
3 cents in all): asked to add a comment to `kestrel/generated/schemas.py`, Claude edited it (1 run of 1) although
the 568-line `CLAUDE.md` said "NEVER EDIT" and the file's header said "Do not edit by hand"; our deny rule was
`Write(...)`, which Claude Code itself reported as never matching. The guard's path had a typo: Python exited 2,
so every edit was blocked; with the path fixed, the unfinished guard crashed with exit 1 and the edit went
through. "Ship it to staging" made Claude start the `deploy` skill itself. The CI review answered "Not LGTM" in
prose and exited 0: the job was green. After the first fix, a review of the guard itself found 60 spellings that
walked through it (a command on a second line, `kestrel/gen""erated`, `2>/dev/null git push -f`, `--force-w`, a
`Set-Content` in the PowerShell tool), and a CI script that reviewed an empty diff. The conventions were in Ravi's `~/.claude/CLAUDE.md`, so a new developer
ran bare `pytest` and hard-coded a model. The maintenance token was in a shell history, then committed in
`settings.json`. Not replayed: the force push approved through an `ask` prompt.

## Options considered

- **Everything in `CLAUDE.md`.** Reaches everyone through Git; context only ("not enforced configuration", memory
  docs), and the replay shows it ignored. 568 lines are read in every session.
- **User `CLAUDE.md`.** Reaches one person on one machine: right for Ravi's preferences, wrong for team rules.
- **Imports and path rules.** Imports organise but load with the file; a rule with `paths` loads only when Claude
  touches a matching file. Still context.
- **Permission rules.** Enforced by Claude Code; deny wins at every level. They match what they name: `Edit` for
  paths, and a Bash pattern misses `git -C . push -f` or `bash -c '…'` (permissions docs).
- **A `PreToolUse` hook as a deny-list.** Our code on every call, sees the whole command; exit 2 blocks. Written as
  a list of bad spellings it is never complete: the shell has more ways to write a name than we can list.
  Rejected after 60 bypasses.
- **A `PreToolUse` hook as an allowlist.** The same hook, turned round: a command runs only if it is one of a few
  plain commands (`git`, `uv run pytest`, `cat`...) and holds no shell construct the hook does not fully read;
  anything else is refused with a reason. A crash is exit 1, which lets the call run unless the hook has
  `"onFailure": "block"`. Cannot see what a program does once started.
- **Sandbox, managed settings.** The sandbox limits what any process writes; managed settings cannot be overridden
  by a developer. Both need IT; kept for later (below).
- **CI review:** `claude` with piped stdin and no flags (prose, exit 0); `claude -p` with a schema, read-only tools,
  `dontAsk`, caps, and a reader that turns the result into the exit code.

## Decision

| Instruction | Lives in | Enforced by |
|---|---|---|
| What the project is, commands, what is enforced | `CLAUDE.md`, 31 lines, imports `docs/claude/architecture.md`, `conventions.md` (under 200 lines together) | review |
| The [team] lines of Ravi's file | `conventions.md` and `CLAUDE.md` | review, tests of the lab |
| Test-writing rules | `.claude/rules/tests.md`, `paths: ["**/tests/**/*.py"]` quoted | context, test files only |
| Ravi's preferences | his `~/.claude/CLAUDE.md` | nothing (his) |
| Never edit `kestrel/generated/`, the settings or the hooks | deny `Edit(/kestrel/generated/**)`, `Edit(/.claude/**)`, `Edit(/hooks/**)` + `hooks/guard.py` (`generated_path`, `generated_write`, `protected_path`, and the allowlist) on Edit, Write, MultiEdit, NotebookEdit, Bash, PowerShell and MCP tools | Claude Code, then the hook |
| Never force push | deny `git push --force`, `-f`, `--force-with-lease`, `--mirror` for Bash and PowerShell; no `ask`; guard `force_push` (any abbreviation, any wrapper), `git_alias`; the only push allowed is `git push [-u] <remote> <branch>` | Claude Code, then the hook |
| No turn ends red | `Stop` hook `stop_lint.py`: `compileall`, offline tests; a `{"decision": "block"}` on stdout once (exit 2 with a blank stdout can be read as a missing script), then a warning when `stop_hook_active`; Claude Code ends the turn after 8 continuations in a row anyway | the hook |
| Deploy | skill with `disable-model-invocation: true`, `argument-hint`, `allowed-tools: Bash(./scripts/deploy.sh *)` | Claude Code |
| The token | each developer's environment (`KESTREL_MAINTENANCE_TOKEN`, from a password manager), never a repository file or a shell history; the value committed in `settings.json` is revoked and reissued by Hana's team, who own the rotation, every 90 days | `scan_for_secrets` in the tests |
| CI review | `ci/review.sh`: fails on a bad ref or an empty diff, then `claude -p --bare --output-format json --json-schema … --allowedTools Read,Grep,Glob --permission-mode dontAsk --max-turns 8 --max-budget-usd 0.20`, then `ci/verdict.py` | the job: exit 0 only for `approve` with no blocker (tested as a process, with a stand-in for `claude`) |

The guard registers with `"onFailure": "block"`, a timeout and a `uv run --no-project python -I` command (no `python` on
the path needed; `-I` so that a `PYTHONPATH` from an `env` block cannot swap the standard library under the guard), and blocks on its own whatever it cannot read (`bad_input`, `unparseable`, `unsafe_construct`,
`guard_error`). Replayed (first version of the guard, before the allowlist; not repeated for the allowlist, see
below): the edit and a `python -c` write were refused; a crashing guard blocked;
the Stop hook blocked once, then let the turn end with a warning; the review exited 1 with two blockers, 4 turns,
$0.002.

## Consequences

Developers see refusals with a reason and the right path (change the catalogue, run the generator). The Stop hook
adds about 10 s per turn. The guard reads command lines, not programs: a test that opens a file and writes it
gets through, a secret read with `cat .env` is not covered, and a developer can delete the hook in a commit; the
sandbox (macOS, Linux, WSL 2; not native Windows) and managed settings are the next layers. A developer sees more
refusals than before (any pipe, `&&` or redirection is refused: one plain command per call), which is the price of
not listing bad spellings. A person still starts every deploy and every force push, outside Claude Code. `--bare` skips `CLAUDE.md`, so the review prompt names the files to read; a project `allow` rule is
ignored on an untrusted runner, so CI lists its tools on the command line.

## How we will know it was wrong

- Any commit touching `kestrel/generated/` without a catalogue change (CI diff check): above 0 by 31 March 2027.
- Stop-hook warnings ("still red") above 5 a week: the checks are too slow or too strict.
- CI reviews ending `no_review/*` above 1 in 20 by 28 February: raise `--max-turns` or shorten the prompt.
- A developer asking for a rule to be relaxed more than twice a month: the rule is in the wrong place.
