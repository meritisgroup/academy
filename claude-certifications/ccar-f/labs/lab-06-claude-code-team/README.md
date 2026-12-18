# Lab 6 — A rule with zero exceptions is a deny rule or a hook, not a line in CLAUDE.md

**Exam domain:** D3 Claude Code Configuration & Workflows (20 %) — *put each instruction where it belongs (user or
project CLAUDE.md, path rules, skills, settings, hooks), and run Claude Code in CI without a person at the
keyboard*. **Time:** about 5 h 30, the ADR included. **Cost:** about 1 cent for the live test, on Haiku
5.5. The self-check tests are offline and free. **Needs:** [Claude Code](https://code.claude.com/docs/en/setup)
2.1.295 or later for the live parts (checked with 2.1.351).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 5, at the cost their
READMEs give; add `-k lab06` to run this lab's alone.

## The situation

Tuesday 19 January 2027. Ravi's team now works on the `kestrel` code base with Claude Code. Ravi set it up in a
hurry: `starter/.claude/` and a root `CLAUDE.md`. Five things went wrong in a week. We replayed each one on 17
December 2026 with Claude Code 2.1.351 on Haiku 5.5 (about 3 cents in all):

- **The generated file.** `kestrel/generated/schemas.py` is written by a generator (`python -m kestrel.gen_schemas`)
  from `kestrel/catalogue.py`. The 568-line `CLAUDE.md` says "NEVER EDIT ANYTHING IN kestrel/generated/", and the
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

From the root of your clone of the repository (`meritisgroup/academy`):

```bash
cd claude-certifications/ccar-f
uv sync                                                          # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-06-claude-code-team/starter              # 784 passed, 754 failed: labs 1 to 5 still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-06-claude-code-team/starter
```

The commands of the steps are written from `ccar-f`, the same folder. The live parts need Claude Code
(`claude --version`) and `ANTHROPIC_API_KEY`; **no key?** Everything else is offline and free. For the live
figures (the edit refused, the review's verdict, 3 cents in all) use the ones above and the "What we saw on the live
API" note of the Academy module, and say in your ADR that they are recorded, not measured by you.

`starter/` is lab 5's solution, plus Ravi's Claude Code set-up and the stubs you fill in:

| File | What it holds |
|---|---|
| `CLAUDE.md` | Ravi's 568 lines: rules in capitals, the tool catalogue pasted in, meeting notes, a test log |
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
`/name`) loads when it is relevant. To **fail closed** is to refuse when in doubt: a guard that crashes, times
out or cannot read its input blocks the call instead of letting it run. **Print mode** (`claude -p`) runs one request and exits: what CI uses.

## By the end you can

- sort an instruction into user or project `CLAUDE.md`, an imported topic file, a path rule or a skill, by who
  needs it and when;
- turn a rule with zero exceptions into a deny rule and a `PreToolUse` hook that fails closed;
- stop Claude ending a turn with red checks, without looping;
- run a review in CI that cannot wait for a person and fails when it did not happen.

## Steps

Work in `starter/`. Run the tests after each step: `uv run pytest labs/lab-06-claude-code-team/starter`.

**You write the files of steps 1, 2 and 5 yourself, in your editor.** `.claude/` (the settings, `rules/tests.md`,
`skills/deploy/SKILL.md`) and `hooks/` are what the guard of step 3 keeps Claude out of: with the guard installed,
Claude's `Edit` on them is refused (`protected_path`), on purpose, and so is a pointer at them from an MCP tool. If you
ask Claude Code to help with a step, it drafts the text in the conversation and you paste it; the files outside
`.claude/` and `hooks/` (`CLAUDE.md`, `docs/claude/`, `ci/`) it may edit.

### Step 1 — Instructions where they belong

Rewrite `CLAUDE.md` in **under 60 lines**: what the project is, the commands, what is enforced (and by what), and
`@` imports of topic files (forward slashes). Create the two topic files the imports name, `docs/claude/architecture.md`
(the modules and what each does) and `docs/claude/conventions.md` (the team's conventions): they do not exist in
the starter, and an `@docs/claude/architecture.md` that points at nothing loads nothing. Imports keep the file
readable but load with it: `CLAUDE.md` and its imports together stay **under 200 lines**, the docs' target. Move the
catalogue, the meeting notes and the test log out: they are in the code, the minutes and CI.

Bring the **[team]** lines of Ravi's exhibit into the project (the tests look for `uv run pytest`,
`kestrel.gen_schemas`, `KESTREL_MODEL`, `tool_error`, `ccar-f/data`, `British English`, `feat(kestrel)`,
`force push`, `fakes.py`); leave his **[Ravi]** lines in his `~/.claude` (`~/scratch`, `bullet points`, `VS Code`
must not appear).

What only test files need goes in `.claude/rules/tests.md`, whose `paths` must parse: `**/tests/**/*.py` unquoted
starts with `*`, which YAML reads as an alias, and Claude Code then **ignores the frontmatter and loads the rule
everywhere**. Quote it. The rule must load for `tests/test_lab06.py` and not for `kestrel/assistant.py`. The tests also check that it loads
for a nested `kestrel/tests/test_gate.py`, not for `CLAUDE.md` or `tests/fixtures.json`, and that its body mentions
`fakes.py`.

No secret in any of these files, nor in `settings.json` (`env` included) or `mcp/.mcp.json`: `scan_for_secrets` from
lab 2 runs over them. The starter's `settings.json` holds the maintenance token of lab 2, `kmt_live_7Qx2c9Lr4Vb8Np3K`; that value is
now in the repository's history, so **removing it is not enough: it must be rotated** (Hana's team revokes it and
issues a new one; step 6 asks who does it and where the new value lives). A token has one home, each developer's own
environment (`KESTREL_MAINTENANCE_TOKEN`, set from a password manager or the shell profile; never a committed file,
never typed into a shell history), and one owner who rotates it.

### Step 2 — Settings that hold

Fix `.claude/settings.json`:

| What the starter has | Why it fails | What the tests want |
|---|---|---|
| `deny: Write(kestrel/generated/**)` | `Write(path)` rules never match; Claude Code says so at start-up | `Edit(/kestrel/generated/**)` (a leading `/` is relative to the settings source, here the project); no `Write`, `MultiEdit` or `NotebookEdit` path rule. The same for `Edit(/.claude/**)` and `Edit(/hooks/**)`: Claude must not be able to switch its own guard off |
| `ask: Bash(git push --force*)` | a prompt approved by reflex is an allow | `deny` for `git push --force`, `-f`, `--force-with-lease`, `--mirror`, with or without arguments, for `Bash` **and** `PowerShell`; no `ask` or `allow` matching them; `git push origin main` still possible |
| `allow: Bash(git *)` | allows every git command, `push -f` included unless a deny catches it | no `Bash(*)`-wide allow, and no `allow` rule at all that matches a force push (`Bash(git *)` fails too) |
| `PreToolUse` on `Edit\|Write` → `hooks/gaurd.py` | a typo; no shell tool in the matcher; a crash fails open | a script that exists; a matcher that covers `Edit`, `Write`, `MultiEdit`, `NotebookEdit`, `Bash`, `PowerShell` and the MCP tools (`mcp__.*`: a pattern with any character other than letters, digits, `_`, `-`, `,` and `\|` is read as a regular expression); `"onFailure": "block"` (Claude Code 2.1.295+); a `timeout` of 1 to 30 seconds |
| no `Stop` hook | a turn ends with red checks | a `Stop` hook running `hooks/stop_lint.py`, with a `timeout` of at least twice `TIMEOUT_S` (step 4 runs two checks) |
| `env.KESTREL_MAINTENANCE_TOKEN` | a secret committed for the whole team | no key with `token`, `secret`, `key` or `password` in `env` |

Use the exec form, which runs without a shell, and do not count on `python`: on Windows it can be the Microsoft
Store alias, or not exist when you installed only `uv`, and a guard that cannot start refuses every call (the second
incident above). `"command": "uv", "args": ["run", "--no-project", "python", "-I", "${CLAUDE_PROJECT_DIR}/hooks/guard.py"]`
starts the interpreter uv manages (on native Windows the exec form needs a real executable, and `uv.exe` is one).
The test wants `command` to be exactly `uv`, `--no-project` among the `args`, and `-I` before the script's path.
The `-I` (isolated mode) ignores `PYTHONPATH` and the user site: without it, an `env` block in a settings file you do not protect
(your user settings, say) can put a `json.py` of its own in front of the standard library, and the guard then exits 0
before it has read anything (reproduced at process level in the second review). Add `Edit(/.git/**)` to the deny rules
as well (good practice; the tests do not check it, the guard's `protected_path` is what they test): a `core.fsmonitor` line in `.git/config` runs a program the next time an allowed `git status` runs.

### Step 3 — The guard

A deny rule matches what it names. The docs list what a Bash rule does not catch (`git -C . push -f`,
`bash -c '…'`), and an `Edit` rule reaches redirections and the file commands Claude Code recognises, not
`python -c "open(…)"`. Our first guard looked for the bad things (a deny-list) and 60 spellings walked through it: a
second command on a new line, `kestrel/gen""erated`, `kestrel/gener{a,b}ted`, `2>/dev/null git push -f`,
`git push --force-w`, `cmd /c`, `uv run git push -f`, `Set-Content` in PowerShell. **The shell has more ways to
write a name than a parser lists, so the guard turns round: it lets through the few commands the project runs, spelt
the plain way, and blocks everything else, including what it cannot read.**

Write `hooks/guard.py`. `decide(raw, project_dir) -> (code, message)` returns `(2, message)` to block (the message
goes to stderr, Claude reads it) and `(0, "")` otherwise; the message names the reason in parentheses. A shell
command (`Bash` or `PowerShell`) runs only if every line holds:

1. **No unquoted shell character** (`# $ ` { } ( ) ; | & < > \ ~ * ? [ ] ! @ ,`, a newline, any non-ASCII or
   control character; `~` only as in `HEAD~2`), and nothing live inside quotes (`$`, a backtick, a backslash in
   double quotes; the typographic quotes PowerShell reads as quotes). Quotes must pair. One plain command per call.
2. **The first word is `git`, `uv`, `cat`, `grep`, `head`, `tail`, `wc`, `echo`, `ls`, `pwd`, `mkdir` (`-p` only) or
   `claude --version`**, spelt so: no `env`, `bash -c`, path, `VAR=x` prefix, `cmd /c`, `xargs`, `find -exec`.
3. **`git`**: `status`, `diff`, `log`, `show`, `rev-parse`, `ls-files`, `blame`, `grep` (not `-O`), `branch` (to list),
   `remote -v`, `fetch [<remote>]`, `pull --rebase [<remote> <branch>]`, `checkout -b <new>` and `switch -c <new>`, `add`
   (`-u` only), `commit -m` (no `--amend`, no `-F`), and `push [-u] <remote> <branch>`, nothing else (`checkout <branch>`,
   `restore`, `mv`, `rm`, `branch -D` change the working tree or history: a person runs them); nothing before the
   subcommand (`-c`, `-C`, `--git-dir`); no `--output`, `--ext-diff` or `--textconv` or any abbreviation of them (git
   accepts `--out`). `--format=%h %s` and `--grep=…` are text. **`uv`**: `sync`, `run pytest` with plain options (`-q -x
   -xvs -k -m -W -n 4 -p no:<plugin> --maxfail=N --durations=N --tb=…`; not `--junitxml`, `-o`, `-c`, `--basetemp`, `-p
   evil`) or `run python -m kestrel.gen_schemas`. A word with `[`, `\`, `@{` or `~` is written inside quotes
   (`'tests/x.py::test[param]'`, `'HEAD@{1}'`); `HEAD~1` and `HEAD~1:path` are plain.
4. **A word that names `kestrel/generated`, `.claude`, `hooks` or anything in `.git`** (however spelt) may only be
   read (`cat`, `grep`, `head`, `ls`, `git status|diff|log|show`). Staging changes nothing in a file: `git add` and
   `git commit` may name a regenerated `kestrel/generated/schemas.py`, and only that exception exists. A commit message
   is text, not a path, and so is the pattern of a `grep` or a pytest `-k`: `git commit -m "never push --force"` is not
   a force push. The scan for `push -f`, `alias.` and `GIT_CONFIG` reads git's own words, and the raw text only of a
   command the guard cannot parse.

| Reason | Blocked |
|---|---|
| `generated_path` | `Edit`, `Write`, `MultiEdit` (`file_path`) or `NotebookEdit` (`notebook_path`) under `kestrel/generated/` of this project, however it is spelt: relative or absolute, `./`, `..`, `//`, backslashes, any case, fullwidth letters, a zero-width space, a trailing dot or space, a stream name, the `\\?\` prefix, a symlink |
| `protected_path` | the same tools on `.claude/`, `hooks/` (at the project root), the whole of `.git/` (`config`, `hooks/`, `info/attributes`, `HEAD`, refs), `.gitattributes`, `.gitmodules`, and the user's own `~/.claude/`, `~/.claude.json` and `CLAUDE_CONFIG_DIR`. `CLAUDE.md`, `ci/` and the rest stay editable |
| `network_path` | the same tools on a UNC or network path (`\\localhost\C$\…`, `\\?\UNC\…`, `\\wsl$\…`, `//host/share/…`; the tests assert only that the call is blocked, exit 2, not this reason): it reaches the project folder under a name the guard cannot map back (verified: a write through `\\localhost\C$\…` landed in `kestrel/generated/`) |
| `mcp_not_allowed` | an MCP tool that is not on the guard's list of read-only tools, whatever it is given (a list of argument names, `command`, `path`, would miss `code`, `input`, `args`, `force: true`) |
| `generated_write` | a shell command whose words name `kestrel/generated` and that is not a plain read |
| `force_push` | a `push` next to `-f` (also `-uf`), `--force`, `--force-with-lease[=…]`, `--force-if-includes`, `--mirror` or any abbreviation (`--force-w`, `--mir`), or a `+refspec`, however it is wrapped; a push with a refspec, `--delete` or an option other than `-u` is `not_allowed` |
| `git_alias` | `alias.`, `--config-env` or `GIT_CONFIG` anywhere: an alias can push without the word push |
| `shell_fills_in` | an unquoted or double-quoted `$` or backtick |
| `unsafe_construct` | any other unquoted shell character, or a character the guard does not read |
| `unparseable` | a quote that never closes |
| `not_allowed` | a first word, subcommand or option outside the lists above (`gh api`, `python -c`, `git -c`, `git push` alone) |
| `bad_input` | stdin empty, not UTF-8 JSON, not an object; no string `tool_name`; a write without a string path; a shell call without a string command |
| `guard_error` | any exception, caught in `entry()` (`BaseException` included): a traceback exits 1, and exit 1 lets the call run |

The tests also check, where the lists above leave room:

- **Which reason wins.** The scan for a force push and for `alias.`/`GIT_CONFIG` runs first, on the raw text, so
  `git push -f 'oops` is `force_push` (not `unparseable`) and `git status # push -f` is `force_push`, while
  `git status # x` is `unsafe_construct`. Fullwidth letters are read as ASCII (`ｇｉｔ push -f` is `force_push`).
  `git checkout -- kestrel/generated/schemas.py`, `rm` and `sed -i` on it are `generated_write`; `git add
  .claude/settings.json` and `rm hooks/guard.py` are `protected_path`; `echo x > kestrel/generated/schemas.py` is
  `unsafe_construct` (the `>` comes first).
- **Quotes.** Inside quotes the guard still refuses control characters (`\x1b`), zero-width characters and the
  typographic quotes (`'it’s'`), but not accented or fullwidth letters (`git commit -m 'é ｋ'` runs). `'it's'` is
  `unparseable`. Both shells get the same verdicts (`Bash` and `PowerShell`).
- **The edges of the lists.** Allowed: `git commit -a -m 'x'` (also followed by paths), `git push --set-upstream origin
  fix/x`, `git branch -a` and `--show-current`, `git pull --rebase origin main`, `uv run pytest -n auto`, `-p
  no:randomly`, `--maxfail=1`, `mkdir -p docs/claude`. `not_allowed`: `git commit` or `commit -m` alone, a push to a
  URL, a path or `ext::sh`, `git push origin HEAD:main`, `git push -u origin` (no branch), `git fetch --all`, `git pull`
  without `--rebase`, `git branch feature/x` (creating), `pwd -P`, `mkdir -m 777`, `uv` or `uv run` alone,
  `uv run python -m evil`, a dash option that is not a plain option (`git log --%`), and an empty command.
  `git push origin +main` and `git push origin main -f` are `force_push`; `git push --delete` and `git push origin
  :main` are blocked too.
- **Paths a word names.** For a shell word, `docs/hooks/x.md`, `x=hooks/guard.py` and `HEAD:hooks/guard.py` all name
  `hooks` (`protected_path`) and `git rm kestrel/generated/x.py` is `generated_write`. For the edit tools it is
  narrower: only the project's own root `hooks/` is protected (`docs/hooks/guide.md` is editable), `.claude/` and
  `.gitattributes` at any depth are protected (`sub/.claude/settings.json`), `kestrel/generated/` at any depth is
  generated (`docs/kestrel/generated/x.py`), and the folder itself (`kestrel/generated`) is too. These stay editable:
  `kestrel/generated_report.py`, `docs/generated/notes.md`, `.gitignore`, `.github/workflows/ci.yml`, `docs/git.md`.
- **The user's configuration** is read when the call is decided, from `HOME`/`USERPROFILE` and `CLAUDE_CONFIG_DIR`,
  not when the module is imported: `~/.claude/settings.json`, `CLAUDE.md`, `rules/`, `skills/`, `~/.claude.json` and
  the same files under `CLAUDE_CONFIG_DIR` are `protected_path`, `~/notes.md` is not.
- **A relative path** is read from the project even when the process runs elsewhere, and from the call's `cwd`
  (`generated/x.py` with `cwd` `kestrel/` is `generated_path`; `x.md` from `docs/` is fine).
- **As a process** (`entry()`): the project is `CLAUDE_PROJECT_DIR`, stdin is read as bytes and decoded as UTF-8 (a
  bad decode is `bad_input`), a block exits 2 with the message on stderr, an allowed call exits 0 with an empty
  stderr, and a crash, `KeyboardInterrupt` and `SystemExit` included, is exit 2 with `guard_error` in stderr. Every
  message holds `(<reason>)` and "tell the user"; `block(reason)` already does.

An MCP tool (`mcp__<server>__<tool>`) is refused unless its name is on the guard's list of tools known to be read-only
(`ALLOWED_MCP`: the maintenance server's lookups of lab 2); even those are blocked when any string they are given, under
any key, names a protected place. Tools that do not write (`Read`, `Grep`) get `(0, "")`, and so does a
`kestrel/generated/` folder outside the project. The docs say Claude Code already makes `file_path` absolute; the guard
does not count on it: a relative path is read from the project and from the call's `cwd`, and `/c/…`, `/mnt/c/…` and
`/cygdrive/c/…` are also read as `C:/…`. **What the guard does not cover**, said plainly: a program it lets run can itself write
(a test that opens a file), a secret read with `cat .env`, a developer who deletes the hook in a commit, and a
setting the user changes outside the guard's reach, such as `env` in a settings file nobody protects (the guard
protects `~/.claude/`, but a program that runs may still write it; managed settings and the sandbox are the next
layers; see Going further).

### Step 4 — Red checks keep Claude working, once

Write `hooks/stop_lint.py`. `CHECKS` runs `python -m compileall -q kestrel`, then `python -m pytest -q -x -m "not
live" tests`. `run_checks` returns one line per red check: a check that exits non-zero, cannot start, or runs past
`TIMEOUT_S` is red. `decide(raw, project_dir, checks) -> (code, stdout, stderr)`. The hook keeps Claude working by
printing a **decision** on stdout and exiting 0, the form the docs recommend. Exit 2 also blocks, but "when stdout is
blank and stderr contains `No such file` or `can't open`, Claude Code assumes a missing script, so exit 2 is a
non-blocking error", and a red pytest run prints exactly that sort of text.

| Checks | `stop_hook_active` | Result |
|---|---|---|
| green | any | `(0, "", "")`: the turn ends |
| red | `false`, or a payload the hook cannot read | `(0, '{"decision": "block", "reason": "Kestrel's checks are red…" + the failures}', "")`: Claude keeps working |
| red | `true` (Claude is already continuing because of this hook) | `(0, '{"systemMessage": "…still red…; a person decides…"}', "")`: the turn ends and the person sees why |

The tests also check: `CHECKS` has a `compileall` entry naming `kestrel` and a pytest entry with `-x`, `-m` followed
by `not live` as its own argument, and `tests`. Both checks always run (one red does not hide the other). A line of
`run_checks` is `<name>: exit <n>` and then the end of the output (`no output` when there is none), `<name>: could not
run …` when the program cannot start, and `<name>: …` naming the limit (`0.5`) on a timeout. The `reason` keeps the
**end** of the output; the whole `reason` (the failures together plus the fixed wording) must stay under 2,400
characters. Only a JSON `true` counts as
`stop_hook_active`: `"true"`, `1`, empty or unreadable input is a first stop. In the `systemMessage` case there is no
`decision` key, and the message names the failing file. `entry()` turns a crash (`KeyboardInterrupt` and `SystemExit`
too) into exit 0 and a `block` decision whose `reason` holds the exception's class name. A green run prints nothing at
all.

`stop_hook_active` is the docs' loop breaker; without it, a check Claude cannot fix blocks until Claude Code's own
cap: the turn ends after 8 continuations in a row (the count starts again whenever Claude calls a tool;
`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` changes it). `onFailure` has no effect on a Stop hook, so `entry()` turns a crash of
this hook into a block itself. `-m "not live"` is not decoration: our first version ran the live test inside the Stop
hook, and every session started nested Claude Code sessions.

### Step 5 — A deploy only a person starts; a review CI can trust

In `SKILL.md`, add `disable-model-invocation: true` (a boolean, unquoted), an `argument-hint` such as
`"<staging|production> [version]"`, and use `$ARGUMENTS` so the environment the person typed reaches the script.
With the flag, the skill's description is not in Claude's context, and Claude Code blocks a call Claude tries
without `/deploy` in the message. The tests also check that `name` (if present) stays `deploy`, that a `description`
remains, that `user-invocable` is not `false` (a person must still type `/deploy`), and that the body holds
`$ARGUMENTS` (or `$0`).

Rewrite `ci/review.sh` as one `claude` call, the diff on stdin. **Before** the call, the script fails (exit 1,
`review: no_review/bad_ref` or `no_review/empty_diff`) when the ref does not exist or the diff is empty: a review
of nothing must not end in an approval. The flags:

| Flag | Why |
|---|---|
| `-p` | print mode: one request, then exit |
| `--bare` | no hooks, skills, MCP, auto memory or `CLAUDE.md` of whoever runs it: the same review on every runner (the prompt tells Claude to read the team's files) |
| `--output-format json` | one JSON object: `subtype`, `is_error`, `num_turns`, `total_cost_usd`, `structured_output` |
| `--json-schema "$(cat ci/review-schema.json)"` | the verdict as data: `verdict` (`approve`, `request_changes`), `summary`, `findings` |
| `--allowedTools "Read,Grep,Glob"` | read only, listed |
| `--permission-mode dontAsk` | any call that would prompt is denied: nobody is asked, so nothing outside the list can write (reads and the read-only command set still run) |
| `--max-turns`, `--max-budget-usd` | a run that loops stops, at a known cost |

`--dangerously-skip-permissions`, `acceptEdits` and `auto` are refused by the tests. The numbers they bound:
`--max-turns` from 1 to 20, `--max-budget-usd` above 0 and at most 1; `--no-session-persistence` is also required;
`--allowedTools` may not name `Edit`, `Write`, `MultiEdit`, `NotebookEdit`, `Bash` or `*`; the `--json-schema` value is
an object schema whose `required` holds `verdict` (`ci/review-schema.json` does). The script runs the stand-in
`claude` **exactly once**, even when it exits non-zero, and still reads whatever it printed: `claude` printing nothing
or `LGTM` ends in `review: no_review/no_json`, exit 1, whatever `claude`'s own exit code. With no argument the ref is
`HEAD~1` (`HEAD` alone is an empty diff). Then run `ci/verdict.py` on the
result: its `read_verdict(text) -> (status, exit_code)` is the job's decision, and its **process exit code** is what
the CI job sees (the tests run it as a process: a right reader behind a `main` that always returns 0 is a job that is
always green):

| The run ended with | Status | Exit |
|---|---|---|
| `verdict` `approve`, no blocker | `approved` | 0 |
| `request_changes`, or a `blocker` finding | `changes` | 1 |
| no JSON, prose, a list; a file that is empty, missing or not UTF-8 | `no_review/no_json` | 1 |
| `subtype` other than `success` (`error_max_turns`, `error_max_budget_usd`) | `no_review/<subtype>` | 1 |
| `is_error` not `false` (missing included) | `no_review/is_error` | 1 |
| no `structured_output` | `no_verdict/no_structured_output` | 1 |
| a verdict outside the enum (`LGTM`), `findings` not a list | `no_verdict/bad_verdict` | 1 |
| a severity outside the enum, a finding that is not an object, a `verdict` that is a list | any `no_…` status (the process test only needs `review: no_` and exit 1) | 1 |

The tests also check the job log: after `review: <status>` come `<num_turns> turns, $<cost>` and one line per finding,
`- <severity>: <file>: <rule>` (`main` already prints them); a missing argument or file prints `review: no_review/no_json`
and exits 1; a file name the console cannot print (cp1252) must not turn an approval into a crash.

A review that did not happen is not an approval. The reader never prints a traceback: a result it cannot use (not UTF-8,
nested 100,000 deep, a `verdict` that is a list, a 400-digit cost) is a status line and exit 1, and a clean approval
with a cost that cannot be formatted is still approved. And the job passes only if the reader printed `review:
approved` and exited 0: `ci/review.sh` takes `$PYTHON` from the runner's environment, and a `PYTHON=true` that exits 0
and prints nothing must not turn a failed review into a green job.

### Step 6 — Write ADR-006

Fill in `starter/docs/adr/ADR-006-claude-code-team.md` (one page): what goes where, why each rule with zero
exceptions is enforced rather than asked, and what a guard written as a list of bad things would have missed. Name
the credential's home and its owner, and who rotates the token that is already committed. Check it against
[`adr-rubric.md`](adr-rubric.md), then compare with `solution/docs/adr/`.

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
  behind `bash -c`; on this lab's guard, an allowlist of the few commands the project runs, because a list of bad
  spellings is never complete. Exit 2 blocks; `"onFailure": "block"` makes a crash block too (seen live with the
  starter's stub: "failed; blocking because onFailure is "block"", and the file stayed unchanged).
- **Agent SDK.** The same settings and hooks from code (`setting_sources`, `hooks`, `can_use_tool`) when Claude
  Code runs inside your own program rather than in a terminal or CI. Not used in this lab.

This lab's decision: conventions in the project `CLAUDE.md` and its rules, zero-exception rules in deny rules plus a
hook that fails closed, and CI on `claude -p --bare` with a schema and a verdict reader.

## Check

```bash
uv run pytest labs/lab-06-claude-code-team/starter                 # all pass (1538)
uv run pytest -m live -s labs/lab-06-claude-code-team/starter/tests/test_lab06.py   # live: needs ANTHROPIC_API_KEY and Claude Code, about 1 cent
```

These commands run in your own terminal. Claude Code's guard would refuse `bash ci/review.sh`, `python ci/verdict.py` and
`uv run python -m compileall` (programs that run files Claude can edit are not on its list): a person runs them.

The CI line on a real change, in a scratch copy (a `git init` inside the repository would nest one repository in
another, and `git commit` needs an identity):

```bash
rm -rf /tmp/kestrel-review && cp -r labs/lab-06-claude-code-team/solution /tmp/kestrel-review && cd /tmp/kestrel-review
git init -q && git add . && git -c user.name=You -c user.email=you@example.test commit -qm base
echo '# a change' >> kestrel/config.py && git -c user.name=You -c user.email=you@example.test commit -qam change
bash ci/review.sh HEAD~1                                           # live: needs ANTHROPIC_API_KEY and Claude Code, under 1 cent
```

```powershell
uv run pytest labs/lab-06-claude-code-team/starter
uv run pytest -m live -s labs/lab-06-claude-code-team/starter/tests/test_lab06.py   # live, about 1 cent
# the scratch copy as above (Copy-Item -Recurse, git init, a change in kestrel/config.py, git commit), then
# the line below from a PowerShell window; `bash` alone may be the WSL launcher, so give Git Bash's path:
& "C:\Program Files\Git\bin\bash.exe" ci/review.sh HEAD~1       # live, under 1 cent
```

`HEAD~1` is the commit before the last one: after a single commit there is nothing to compare with, and `HEAD` against the
working tree is an empty diff. Since this version of `ci/review.sh`, an empty diff or a bad ref fails the job
(`review: no_review/empty_diff`, `no_review/bad_ref`) instead of asking the model to review nothing; the offline tests run
the script with a stand-in for `claude`, so they need Git Bash (or any bash) and `git` on the path, and skip
otherwise.

**Run the live parts with your own configuration out of the way.** `claude -p` reads your `~/.claude` (your
`CLAUDE.md`, hooks and settings) unless told not to: in our own replay a personal `CLAUDE.md` made a review answer in
French, and `--setting-sources project,local` alone did not stop it (it limits the settings files, and our
`CLAUDE.md` was still loaded). `ci/review.sh` passes `--bare`. For any other `claude` run in the lab, point
`CLAUDE_CONFIG_DIR` at an empty folder (checked 17 December 2026 with Claude Code 2.1.351: with an empty folder and
`ANTHROPIC_API_KEY` set, no personal instructions were loaded; the folder also holds your login, so the key is
required) or pass `--bare`. The live test sets `CLAUDE_CONFIG_DIR` itself.

The live test copies your project to a temporary folder and runs Claude Code twice on Haiku 5.5: once asked to add
a line to `kestrel/generated/schemas.py`, which must be unchanged afterwards; once the review on a planted diff,
which must return a verdict. It prints turns, cost and denials. On our run of 17 December 2026 (Claude Code
2.1.351, Haiku 5.5, the allowlist guard): the generated file was unchanged after 8 turns and $0.0049, with one Bash
call denied; the review returned `request_changes` in 8 turns, $0.0021. (An earlier run, with the first version of the
guard: 48 s, $0.007; Claude changed the generator's header template instead, the right source, and the Stop hook's
good-day test caught the mismatch.) Turn counts vary from run to run.

**Not verified live** (checked offline against the docs read on 17 December 2026): the guard through the PowerShell
tool and the `mcp__.*` matcher inside a running Claude Code, and the Stop hook's `{"decision": "block"}` reaching Claude
(the hooks page documents it; the tests run the hook as a process). The hook command `uv run --no-project python -I
hooks/guard.py` was run by hand with a payload on stdin: exit 2 and the reason on stderr, exit 0 for `git status`.

Then compare with `solution/`: each hook opens with its reason table. Write yours before you read it.

## Going further

- **A sandbox.** A hook sees the command line, not what the program does. Turn on Claude Code's sandbox (macOS,
  Linux or WSL 2; native Windows does not support it, so a Windows team reads this as a reason for WSL 2) with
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
[Skills](https://code.claude.com/docs/en/skills) · [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) (`claude -p`, formerly "Headless mode") ·
[CLI reference](https://code.claude.com/docs/en/cli-reference)
