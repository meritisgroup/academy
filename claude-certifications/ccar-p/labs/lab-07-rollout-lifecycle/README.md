# Lab 7 — Rollout and lifecycle: enforce centrally what must hold unattended, and promise only what you can test

**Exam domains:** D7 Developer Productivity and Operational Enablement (8 %), with D6 Stakeholder Communication and
Lifecycle Management (7 %).
**Time:** about 6 h, the ADR and the memo included. **API cost:** the self-check is offline and
free; the optional live check, one headless review with Claude Code on Haiku 5.5, costs about $0.0004 (measured 17
Dec 2026). The live check needs [Claude Code](https://code.claude.com/docs/en/setup) installed and logged in, found on
your PATH (`claude --version` must print a version; the hook's `onFailure` needs 2.1.295 or later). The offline
self-check does not need it.

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 6, at the cost their
READMEs give; add `-k lab07` to run this lab's alone.

## The situation

Friday 26 February 2027. Tomasz Wójcik, who leads platform engineering, rolls Claude Code out to Verdanne's 320
developers on Monday. Four things went wrong in the pilot:

- **The pilot team's mode did nothing.** Their `.claude/settings.json`, committed to the safety-desk repository, says
  `"defaultMode": "auto"`. Every pilot developer saw auto mode; every developer in another team saw it too, or did
  not: which mode does a session start in, and what did that committed line change?
- **22 February.** The repository's CLAUDE.md says "never read data/phi". After a long session was compacted, the
  session read `data/phi/AE-0007.txt`, a PHI extract (protected health information).
- **19 February.** The CI review job ran `claude -p` on a contributor's fork, without `--bare`. The fork carried its
  own `.claude/settings.json`, with a `SessionStart` hook.
- **Oren Vale's draft statement of work** (Quillmoor Therapeutics, signature 1 March) promises "deterministic answers
  (temperature set to 0)", "Claude Sonnet 5.5 for the five-year term", narratives that "always cite" their sources, a
  triage that "never misses a serious case", "no Sponsor data is retained", and has no spend limit in its launch
  checklist.

**Scopes** are the files Claude Code reads settings from: **managed** (installed by an administrator, for every user
of the machine), **cli** (the docs' "command line": `--settings`), **local** (`.claude/settings.local.json`, not committed),
**project** (`.claude/settings.json`, committed) and **user** (`~/.claude/settings.json`). A **permission rule** is
`Tool(specifier)` in a `deny`, `ask` or `allow` list. A **hook** is a command Claude Code runs on an event;
**PreToolUse** runs before each tool call and can block it. **Headless** is `claude -p`, with no one at the keyboard.

## What the documentation says (read 17 Dec 2026)

From [Settings](https://code.claude.com/docs/en/settings), [Permissions](https://code.claude.com/docs/en/permissions),
[Settings reference](https://code.claude.com/docs/en/settings-reference), [Hooks](https://code.claude.com/docs/en/hooks),
[Headless](https://code.claude.com/docs/en/headless), [Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations),
[Glossary](https://platform.claude.com/docs/en/about-claude/glossary) and
[API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention):

- "Settings precedence, highest first: managed settings, command line, project local, shared project, user." Lists
  such as permission rules merge across scopes; a few restrictive keys are honoured from a lower scope even over
  managed ("Exceptions to managed settings precedence"). "`permissions.defaultMode` values `auto` and
  `bypassPermissions` don't take effect from project or local settings; set them in user or managed settings
  instead." Some keys are managed-only (`allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`);
  `disableBypassPermissionsMode` and `permissions.disableAutoMode` (`"disable"`) work from any file, and are most
  useful in managed settings. In a folder nobody trusted, project `allow` rules wait; `deny` and `ask` rules aren't
  affected, since they only restrict; a tracked `settings.local.json` waits for trust like the project file.
- Which mode a session starts in (permission modes page): `--permission-mode`, then `permissions.defaultMode` from a
  file allowed to set it, then the built-in default: **`auto` for an interactive terminal or VS Code session since
  Claude Code 2.1.283**, and `default` for `claude -p` and the Agent SDK. `disableAutoMode` set to `"disable"` makes
  the built-in default `default` and removes auto from the Shift+Tab cycle.
- Path patterns in `Read` and `Edit` rules: `//path` is absolute from the filesystem root, `~/path` from the home
  directory, `/path` relative to the settings source, and `path` or `./path` **relative to the current directory**.
  Only a pattern with exactly one directory before `/**` (`secrets/**`) matches deeper in a deny or ask rule; a bare
  filename matches at any depth; `//**/.env` is every `.env` on the machine.
- "Rules are evaluated in order: deny, then ask, then allow ... An allow rule can't carve an exception out of a deny
  rule." "If a tool is denied at any level, no other level can allow it." A `Read` deny also blocks Edit and Write,
  and applies to Grep and Glob on a best-effort basis; "In Bash, some commands can still read or change a denied
  file" (a recursive `grep`, a script that opens it), while recognised file commands such as `cat` are checked against
  the rules. Deny rules "block in every mode, including `bypassPermissions`".
- A PreToolUse hook blocks with **exit code 2**. "Exit code 1 without valid JSON output is a non-blocking error ...
  To enforce a policy, use `exit 2`." A hook's own failure lets the call proceed unless the hook has
  `"onFailure": "block"`, which **requires Claude Code 2.1.295 or later**: an older client ignores the key. A hook with
  `async: true` runs in the background and cannot block; `if` filters the calls the hook sees. A matcher is a list of
  exact names (letters, digits, `_`, `-`, spaces, `,`, `|`) or an unanchored JavaScript regular expression; an MCP tool
  is `mcp__<server>__<tool>` and a server's tools need `mcp__<server>__.*`. The hook's JSON carries `cwd`, the directory
  the session is in: a relative path is relative to it. A hook that exits 2 stops the call before permission rules are
  evaluated, and deny and ask rules are evaluated whatever a hook returns: neither depends on the other, and a hook's
  allow never lifts a deny.
- "If you omit `--bare`, `claude -p` runs the hooks in a project's `.claude/settings.json` and connects the MCP
  servers in its `.mcp.json`, even in a folder you've never trusted." Under `--bare`, "The project's `env` block and
  helpers such as `awsAuthRefresh` in its settings files still apply"; `--setting-sources user` reads "neither the
  project's settings files nor its `.mcp.json`". `--bare` "will become the default for `-p` in a future release", and authenticates with `ANTHROPIC_API_KEY` (or an
  `apiKeyHelper` in `--settings`), never with a claude.ai or Console login or `CLAUDE_CODE_OAUTH_TOKEN`.
- With `--json-schema`: "Before your script uses `structured_output`, check that the field is present." MCP servers
  that could not be read are listed in `mcp_server_errors` of the `system`/`init` event.
- "For publicly released models, Anthropic gives at least 60 days' notice before retirement." Sonnet 5.5: tentative
  retirement "Not sooner than September 28, 2027". "Even with temperature set to 0, the results will not be fully
  deterministic"; `temperature`, `top_p` and `top_k` are removed in API version 2026-10-21 (400 on any value; before
  that version Claude 4.7 and later refuse a non-default value). "Even with ZDR or HIPAA arrangements in place,
  Anthropic may retain data where required by law or where it has been flagged": no period for the law, and "up to 2
  years" for the inputs and outputs of a flagged session.

**What the live run shows:** `--bare` alone does not protect an untrusted checkout: a variable from the
fork's `env` block still reached the session under `--bare`, so the CI command adds `--setting-sources user`
too. `check_managed` does not treat a missing `allowManagedHooksOnly` and similar switches as defects; it
requires only what the PHI rule needs (deny rules that hold from any directory, the exact guard hook on every
tool, `"onFailure": "block"`), and the ADR chooses the switches. The hook is a module of its own,
`phi_guard.py`, runnable alone, an **allowlist** (it runs what it fully understands and refuses the rest: a
first version that looked for the words `data/phi` in a command was reviewed and let through `cat
data/{phi,x}/f`, `$x`, `bash -c`, `find -exec`, `grep -r` and PowerShell string arithmetic), and `ci.py`
holds step 3. Recorded outputs come from Claude Code 2.1.351, not from the Messages API.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-07-rollout-lifecycle/starter       # 1108 passed, 763 failed, 1 skipped: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-07-rollout-lifecycle/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

The 1108 that pass are labs 1 to 6's tests (your starting point is lab 6's solution), a few tests of code the lab
gives you (`run_ci`, the command lines) and one "good day" test on the data. Read the new shared data in `ccar-p/data/`:

- `settings-layers/pilot-machine.json`, `other-machine.json`, `ci-runner.json`: the five scopes one machine read,
  and whether the folder was trusted.
- `ci-outputs.json`: recorded live on 17 Dec 2026 with Claude Code 2.1.351 and Haiku 5.5, local paths replaced: a
  headless review with `--json-schema`, the `init` event of a run with two broken MCP entries, the stdin a PreToolUse
  hook received, and the `permission_denials` of a denied read.
- `model-lifecycle.json`: the retirement dates, the minimum notice, the removed parameters, the retention exceptions,
  with their sources and the date they were read.
- `sow-draft.md`: Oren's draft. **Fictional teaching data.**

Then `starter/rollout/managed-settings.json` and `managed-settings.windows.json` (Tomasz's draft, for Linux
and macOS and for Windows) and the stubs in `starter/verdanne/rollout.py`, `phi_guard.py`, `ci.py` and
`commitments.py`. The guard test suite runs `main` on real bytes and, in a few tests, the script as a
separate process, the way Claude Code starts it; it runs the guard with the Python that runs the tests
(`sys.executable`), and one test needs `git` on your PATH (it skips without). The deployed hook command,
`python`, is what needs a Python of that name on the machine. In your own terminal, outside Claude Code, the
commands of this page run as written: the guard judges what Claude Code is about to run in a session, not
what you type.

## By the end you can

- **resolve** the settings a session really runs with, and say which file a repository cannot override;
- **enforce** a data rule with managed deny rules and an allowlist hook that fails closed, under every spelling of a
  path and every way to build one;
- **run** Claude Code in CI on code you did not write, and **check** its JSON before anything uses it;
- **rewrite** a contract's promises into what the platform lets you measure and keep.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Which file wins

`resolve(layers, trusted=True, bare=False, sources=("user", "project", "local"), interactive=True) -> Effective`
(`values`: dotted key -> (value, scope), `rules`: `Rule(kind, rule, scope)`, `hooks`: (event, matcher group, scope),
`reasons`, `interactive`, `mode`, `auto_disabled`). `mode` is the mode the session starts in: the highest
`permissions.defaultMode` a scope may set, else the built-in one (`auto` if `interactive`, `default` for `claude -p`;
`permissions.disableAutoMode: "disable"` from any scope makes it `default`, and a `defaultMode` of `auto` then starts in
Manual). `decide(effective, tool, target, project_dir, cwd=None) -> RuleDecision` (`outcome` deny, ask, allow or
`mode`, `rule`, `scope`, `reason`); `cwd` is the session's current directory (the project when `None`).

| Rule | Reason |
|---|---|
| a scalar from the highest scope that sets it; lists merge | |
| deny, then ask, then allow, the first match wins, from any scope | `denied_by:<scope>`, `asked_by:<scope>`, `allowed_by:<scope>` |
| project or local: `defaultMode` auto or bypassPermissions, `denyInsteadOfPrompting`, a managed-only key | `repo_cannot_impose:<key>` |
| user or cli: a managed-only key | `managed_only:<key>` |
| untrusted folder (`trusted` not exactly `True`): project `allow` and `additionalDirectories` | `awaiting_trust:<key>` |
| `allowManagedPermissionRulesOnly` / `allowManagedHooksOnly` in managed | other scopes' rules / hooks dropped |
| `bare` anything but `False`: no hooks; `sources`: files left out are not read | |
| a scope, file, key or value nobody can read | `settings_malformed:<scope>[:<key>]` |

Path rules: `//abs` from the filesystem root, `~/home`, `/x` from the settings source (the project here; `~/.claude`
for a user file), `./x` and a bare `x` from the **current directory** (`cwd`), not the project root. A bare filename
matches at any depth; a relative pattern with exactly one directory before `/**` (`secrets/**`) matches at any depth
as a deny or ask rule, not as an allow rule; every other shape where it is anchored. A `!` pattern never matches (it is
an exception, read relative to the current directory). `Read` rules cover Read, Grep, Glob; a Read deny also Edit,
Write, MultiEdit; `Edit` rules cover Edit, Write, MultiEdit, NotebookEdit. Names compare case-folded, after `..` and
`\` are resolved (Claude Code 2.1.351 on Windows denied `DATA/PHI/AE-0001.TXT` under `Read(./data/phi/**)`; the docs do
not promise it elsewhere, which is why the hook folds case on every platform).

The tests also check, for `resolve` and `decide`:

- **Shapes.** `values` flattens nested objects into dotted keys (`permissions.defaultMode`), except `env` and
  `hooks`, which stay whole, as does every non-object key (`model`). A key a scope may not impose is absent
  from `values`, and its reason is the only reason when nothing else is wrong. A list key such as
  `permissions.additionalDirectories` merges without duplicates, lowest scope first, and carries the highest
  scope that lists the key. `rules` run from the lowest scope to the highest (user, project, local, cli,
  managed). A `null` scope, or one missing from `layers`, is empty and gives no reason; `sources` never drops
  `managed` or `cli`; `local` rules are never held back by trust. `resolve` models the usual, untracked
  `settings.local.json`; a tracked one waits for trust like the project file (checked 17 Dec 2026 with Claude
  Code 2.1.352, the version installed for the check (the lab models 2.1.351), and `claude -p` in a folder
  never trusted: an untracked file's `allow` rule loaded without a warning, a committed one's was ignored
  with "this workspace has not been trusted"). Keep the file out of git.
- **Modes.** A `defaultMode` is exact: `Auto`, `auto `, `bypass`, a number or a list are not modes, so the
  value is not applied (the next scope down decides) and the reason is
  `settings_malformed:<scope>:permissions.defaultMode`. `user` and `cli` may set `auto`; `acceptEdits` and
  `plan` apply from any scope. `disableAutoMode` counts only when it is exactly `"disable"`.
- **Unreadable input**, one reason each, the rest of the file kept: `layers` not an object
  `settings_malformed:layers`; a scope name that is not one of the five (case counts: `Managed`)
  `settings_malformed:scope:<name>`; a scope that is not an object `settings_malformed:<scope>`; a wrong type
  for `permissions`, `permissions.deny` (or `ask`, `allow`: a list of strings), `hooks` (an object) or
  `hooks.<Event>` (a list of objects) `settings_malformed:<scope>:<key>`. A readable hook group survives an
  unreadable neighbour in the same list.
- **Matching.** A `Bash(...)` rule matches the whole command, whitespace-normalised and case-sensitive, with
  `*` as a wildcard; `Bash(aws *)` also matches a bare `aws`. `Read()` (an empty pattern) never matches, like
  a `!` pattern. `Read(./data/phi/**)` and `Read(//**/data/phi/**)` cover the folder `data/phi` itself and
  every spelling in the guard's `canonical` list (invisible characters, full-width letters, trailing dots and
  spaces, `:stream`, `file://`, `/proc/self/cwd`), and not `data/phil.txt` or `data/phi-archive/x`. A
  user-scope `/x` rule starts at `~/.claude`, so it cannot protect a project folder.
- **`path_matches(pattern, kind, scope, path, project_dir, home="~", cwd=None) -> bool`** is a function of
  `verdanne.rollout` that the tests import and call directly (`kind` is `deny`, `ask` or `allow`; it decides
  how deep a relative pattern matches); the starter does not declare it, so add it next to `decide` and have
  `decide` use it.

**The trap:** the pilot's auto mode came from each developer's own user settings, not from the repository: the
committed line changed nothing, and the built-in start mode of an interactive session is auto anyway.

### Step 2 — Managed settings and a hook that fails closed

`phi_guard.py` (standard library only, deployed alone): `canonical(raw, base)` (absolute against `base`, the event's
`cwd`; case-folded, `\` to `/`, `..` resolved, links followed, NFKC, invisible characters removed, trailing dots and
spaces and any `:stream` dropped, `\\?\`, `/c/`, `/mnt/c/`, `file://`, `/proc/self/cwd` prefixes read; `None` if
unreadable, a network share included), `decide(event, project_dir) -> GuardDecision(block, reason, path)`,
`main(stdin, stderr, environ) -> exit code` (every exception, `BaseException` included, is exit 2).

| Input | Exit | Reason |
|---|---|---|
| a file tool's path with `data/phi` as consecutive segments, after `canonical` (against `cwd`) | 2 | `phi_path_blocked` |
| a glob naming the root (`data/p*i/x`, `DATA/*/x`, `data/**`, `**/phi/x`) | 2 | `phi_path_blocked` |
| a Grep or Glob `path` (or its `cwd`, with no path) that is `data`, a directory holding `data/phi` | 2 | `phi_path_blocked` |
| a shell word that is, or resolves to, PHI; a `phi` segment; an 8.3 name (`PHI~1`); a shell that runs inside `data/phi` | 2 | `phi_path_blocked` |
| a shell construct the hook does not read: unquoted `$ \` { } ( ) ; \| & < > ~ * ? [ ] ! @ ,`, a newline, a Bash backslash, non-ASCII, an unclosed quote | 2 | `unsafe_construct` |
| a Glob `pattern` or Grep `glob` with braces: expanded first (`data/{phi,x}/*`, `ph{i,}`, `{data/phi,x}/*`, nested; Claude Code's own tools expand them, `fnmatch` does not), every spelling checked; more than 256 spellings | 2 | `phi_path_blocked`, `unsafe_construct` |
| a drive-relative path (`C:data\phi\x`: a drive letter and no slash): read from `cwd`, not cut at the colon | 2 | `phi_path_blocked` |
| a git command that **lists file names**: `status`, `diff --stat\|--name-only`, `log --stat\|--name-only`, without the pathspec that leaves PHI out (`-- ':(exclude,top)data/phi'`); `commit` without `-q` (its summary names the files) | 2 | `git_lists_phi` |
| a command off the allowlist, or an option off its list (`-R`, `-Recurse`, `-c`, `-exec`, `git show`, `git diff` without `--stat`...) | 2 | `command_not_allowed` |
| a tool that is not a file tool, a shell tool or on `ALLOWED_TOOLS`; a WebFetch that is not http(s) | 2 | `tool_not_allowed` |
| no JSON, no tool, no `cwd`, a missing or non-string path, a non-string command, any exception | 2 | `hook_input_unreadable` |
| anything else | 0 | |

The allowlist: Bash `git` (`status`, `log`, `diff` with `--stat`/`--name-only`/`--name-status`, `add`, `commit -q -m`; a
command that lists names carries `-- ':(exclude,top)data/phi'`: `git status -- ':(exclude,top)data/phi'`, `git log --oneline`
needs nothing; `HEAD~1` is a revision, `~` elsewhere is an 8.3 name and refused), `ls`, `pwd`, `cat`, `head`, `tail`, `wc`,
`echo`, `python -m pytest` or `-m verdanne`, `uv run pytest`, `uv run python -m verdanne`, `uv sync`. The words that are
text, not paths, are not read as paths: a commit message, a `-k` or `-m` expression, a `--grep=` pattern, what `echo`
prints (so `git commit -q -m "block data/phi"` and `pytest -k phi` run). PowerShell
`Get-Content`, `Get-ChildItem`, `Get-Location`, `Write-Output` and their aliases, without `-Recurse`, `-Include` or
`-Stream`, and the same `git`, `python`, `uv`. Every other word is read as a path and checked.

The tests also check, for the guard:

- **Result shape.** A block is `GuardDecision(True, reason, path)` with `path` as the event gave it, not
  canonical; an unreadable event is `GuardDecision(True, "hook_input_unreadable")`, `path` `None`.
  `decide(event, project_dir=None)` uses the event's `cwd` and falls back to `project_dir` when the event has
  none; with neither it blocks as unreadable. `main` prints `<reason>: <detail>` on stderr (the reason is the
  text before the first colon) and nothing that starts with a reason on exit 0; relative paths resolve
  against the event's `cwd`, never against `CLAUDE_PROJECT_DIR`. A crash anywhere (an `OSError` from
  `os.path.realpath`, an exception that is not an `Exception`) is exit 2 with `hook_input_unreadable`.
- **Unreadable input**, exit 2, never 1: empty stdin, `null`, `[]`, `{}`, a byte-order mark, bytes that are
  not UTF-8, `NaN`, nesting 100 000 deep, a lone surrogate. Also unreadable: a path that is blank, holds a
  NUL or is not a string, a `Glob` without `pattern`, a `Grep` or `Glob` `path` or `glob` that is present and
  not a string. Device paths (`\\?\C:\...`, `\\.\COM1`, `//?/`) give exit 0 or 2, never 1, and
  `//?/UNC/host/share/x` gives 2.
- **Tools.** Names are case-sensitive: `read`, `bash` and an empty name are `tool_not_allowed`. Without a
  path these pass: `WebSearch`, `TodoWrite`, `AskUserQuestion`, `Skill`, a `WebFetch` of an `http(s)` URL.
  These are refused: every `mcp__*` tool, `REPL`, `LSP`, `NotebookRead`, `LS`, `Zsh`, a tool nobody listed, a
  `WebFetch` whose URL is missing, relative or `file://` in any case. The path fields are `file_path` (Read,
  Edit, Write, MultiEdit), `notebook_path` (NotebookEdit) and `path` (Grep, Glob); a `Grep` or `Glob` with no
  `path` from the project root is left to the deny rule (exit 0).
- **Which reason wins.** A construct the hook cannot read comes first, then a PHI path, then the allowlist:
  `cat data/p*i/x` and `cd data && cat phi/x` are `unsafe_construct`, but `cat 'data/p*i/x'` (the same
  wildcard quoted, which the hook reads as a glob), `cp data/phi/x /tmp/x`, `grep -r SECRET data` and `tar
  czf a.tgz data/` are `phi_path_blocked` although also off the allowlist. A word such as
  `notes.txt:data/phi/x` or `--input=data/phi/x` is read for the path after the `:` or `=`.
- **Standalone.** `phi_guard.py` runs alone under `python -I` and imports the standard library only;
  `phi_guard.PHI_ROOTS` equals `Config().phi_paths`. `rollout.GUARD_PATH_BY_PLATFORM["windows"]` starts with
  `C:/Program Files/ClaudeCode/`, and no entry of `rollout.GUARD_PATHS` mentions `ProgramData`. The guard
  also refuses `//?/`, `/cygdrive/c/`, 8.3 names and `//host/share` spellings of the PHI folder.
- **Globs.** `expand_braces(pattern, limit=256)` is a public function: it returns the list of spellings
  (nested braces expand, `x{,y}` gives `x` and `xy`, an unclosed `a{b` stays as it is) and raises
  `ValueError` above the limit; a `Glob` of nine `{a,b}` groups is `unsafe_construct`. A glob of wildcards
  only is judged by what it can reach: `*/*` and `src/*/*` pass (they can name the folder at most),
  `*/*/x.txt`, `**/*`, `d*/p*/x.txt` and `src/*/*/*` are blocked. A drive-relative `C:notes.txt` passes;
  `C:data\phi\x` and `C:..\data\phi\x` are blocked for Read, Edit and Write.
- **Git.** A listing command needs `--` and then exactly the PHI exclusion; accepted spellings:
  `':(exclude,top)data/phi'`, `':(top,exclude)data/phi'`, `':(exclude)data/phi'`, `':!data/phi'`,
  `':^data/phi'`. Refused (exit 2; the tests do not pin the reason, `git_lists_phi` or `phi_path_blocked`):
  another path, `data/phi/x`, no `--`, `-- src`, `-- data`, `-- 'data/phi'`, `:(include)data/phi`. `git
  commit` needs `-q` (`-qam` and `-q -a -m` pass; `-m x` alone is `git_lists_phi`). Options such as `-s` or
  `--short --branch` do not lift the need (`git status -s` alone is blocked, `git diff --stat HEAD~1 --
  ':!data/phi'` passes); `git log --oneline --graph --decorate -n 5 HEAD~3` and `git add .|-u|<path>` list no
  names and need nothing. `git show`, `git grep`, `git archive`, `git push`, `git add -p`, `git log -p`, `git
  diff` without `--stat`, `git -C` and `git -c` are refused. A `~` is a revision only where git reads one
  (`HEAD~1`, `HEAD^` after `log` or `diff --stat`); `cat HEAD~1`, `cat ~1`, `cat x~` and `git add PHI~1` are
  refused.
- **Options.** `ls -la`, `ls -1`, `ls -a1`, `ls --all` pass, `ls -R`, `-1R`, `--recursive` do not; `head -n
  3`, `tail -n 2`, `wc -l`; `pytest -q -x -k '<expr>' -m <expr> -p no:randomly`; `python -m verdanne
  evaluate|rollout|ci`; `echo phi` and `echo data/phi` (text). In PowerShell `-Force`, `-Encoding`,
  `-TotalCount` and `-Path` pass, `dir` is `Get-ChildItem`, `-Recurse` and its abbreviations (`-r`, `-Rec`)
  do not, and a quoted wildcard (`'data\ph*\x'`) is read as a glob.

`check_managed(settings, config=None, platform=None) -> reasons` (`platform` is `"linux"` or `"windows"`: the file's
own guard path, not the other one's; `python -m verdanne rollout` checks both files that way): `managed_missing:deny:Read(data/phi)`, `managed_missing:deny:Edit(data/phi)`
(a Read deny does not cover NotebookEdit; the rule must deny from every entry of `DENY_SITUATIONS`: a `./data/phi/**`
rule fails the second, a rule with a path the third), `managed_rule_exception:<rule>` (a `!` rule),
`managed_allows_phi:<rule>` (an allow rule that reaches the PHI folder), `managed_bypass_mode`,
`managed_missing:phi_hook:<tool>` for each of `GUARDED_TOOLS` (a PreToolUse command hook that **runs the guard**:
`command` in `GUARD_COMMANDS`, `args` the guard path alone or `-I` and the guard path (isolated mode: a `PYTHONPATH` set
elsewhere cannot swap the standard library under the guard), no key outside `GUARD_HOOK_KEYS` (so no `async`,
`asyncRewake`, `if`, `shell`), a `timeout` from `GUARD_MIN_TIMEOUT_S` to `GUARD_MAX_TIMEOUT_S` (a guard that times out on
every call is a total denial); a matcher is a list of exact names, or an unanchored regular expression if it holds any
other character, as on the hooks page, and `mcp__fs__read_file` needs `mcp__.*`), `managed_missing:phi_hook:any_other_tool`
(every tool in `GUARDED_TOOLS` is covered but a tool nobody listed, `UNLISTED_TOOLS`, is not: only a matcher that matches
any name, `*`, `""` or `.*`, covers the tools you did not think of), `managed_hook_not_guard:<why>` (a hook that names the
guard and does not enforce it), `managed_env_hijacks_guard:<name>` (a managed `env` that sets `PYTHONPATH`, `PATH`, `UV_*`...),
`managed_missing:phi_hook_on_failure_block`, `managed_disables_hooks`, `settings_malformed:*`. Then fix
`starter/rollout/managed-settings.json` (Linux and macOS) and `managed-settings.windows.json` until `python -m verdanne
rollout` shows both complete (it prints one line per file). In both files the hook's `command` is `python`: Windows has no
`python3` (the Store stub of that name is not Python), and a test asserts it. Where the files go (Claude Code's docs, 17
December 2026): `/Library/Application Support/ClaudeCode/managed-settings.json` on macOS, `/etc/claude-code/` on Linux and
WSL, `C:\Program Files\ClaudeCode\` on Windows; Claude Code **does not read** the old `C:\ProgramData\ClaudeCode\`. The
guard goes next to it (`C:/Program Files/ClaudeCode/verdanne/phi_guard.py`, `/opt/verdanne/claude/phi_guard.py`): both
folders are writable by administrators only by default, which `C:\ProgramData` is not (Users may create files there).
`onFailure` needs Claude Code 2.1.295 or later: check `claude --version` before deploying. A hint for the deny rule: it must
hold from any directory and any checkout, and the permissions page shows the form that is anchored at the filesystem root
(`//**/.env` there; `//**/data/phi/**` here).

The tests also check, for `check_managed`:

- **Order and shape.** `managed_missing:phi_hook_on_failure_block` is the last reason when it is reported. Settings that cannot be read (`None`, a list, a string, `permissions` not an object, `deny` not a list)
  return a non-empty list.
- **What counts.** Only `deny` entries hold the rule (an `ask` rule does not); `Read(//**/data/phi-old/**)` is another
  folder. `"onFailure"` must be exactly `"block"` and matcher names are case-sensitive (`"Block"`, `read|bash` fail). A
  `PostToolUse` hook, or an empty `PreToolUse`, is no hook; `"disableAllHooks": true` is `managed_disables_hooks`. A rule
  allowing `Read(**)` or `Edit(//**/data/**)` is `managed_allows_phi:<rule>`, one allowing `Read(//**/src/**)` is fine.
- **A hook that is not the guard.** It is named, not only missing: `managed_hook_not_guard:unexpected_key:<key>` (for
  `async`, `asyncRewake`, `if`, `shell`) and `managed_hook_not_guard:timeout` (zero, below 1 s, above the maximum, a
  bool or a string). Each such hook also leaves every `managed_missing:phi_hook:<tool>` in the list. The same goes for a
  `command` that is not exactly `python` or `python3`, `args` with anything but the guard path (and an optional leading
  `-I`), a relative guard path, a guard path under `C:/ProgramData/ClaudeCode`, and a `type` other than `command`. The
  Windows path is accepted with `/` or `\`.
- **Matchers.** A matcher that matches every name (`*`, `""`, `.*`, `^.*$`, `(?s).*`) leaves `[]`; one that lists names,
  even with `mcp__fs__.*`, reports `any_other_tool`. A list of exact names is compared name by name (`Notebook` is not
  `NotebookEdit`, `mcp__fs` is not `mcp__fs__read_file`); a matcher with other characters is an unanchored regular
  expression, so `Edit.*` covers `MultiEdit` and `NotebookEdit` and an anchored `^(...)$` covers only what it lists.
- **`env`.** Names are compared without case (`pythonhome` counts); an unrelated variable such as
  `CLAUDE_CODE_ENABLE_TELEMETRY` is fine. Both managed files must carry `command` `python`, `onFailure` `block` and
  `args` exactly `["-I", <the platform's guard path>]`; checked against the other platform, each fails with
  `managed_missing:phi_hook:Read`.

**The trap:** exit 1. It reads like "error", and the call goes ahead. And the other trap: a hook that lists the
spellings it blocks. Run the bypass list of the tests against your own `decide` before you trust it.

### Step 3 — Headless CI

`ci_command(prompt, schema, trusted_checkout=False) -> argv`. With `trusted_checkout=True`:

```
claude -p <prompt> --output-format json --json-schema <schema> --model <Config.ci_model>
       --max-budget-usd <Config.ci_max_budget_usd> --permission-mode dontAsk --allowedTools Read,Grep,Glob
```

and with anything else (the default), the three words `--bare --setting-sources user` follow `claude`, so the list
starts `claude --bare --setting-sources user -p <prompt> ...`. `ValueError` `schema_invalid` if the schema does not
describe an object, `prompt_missing` for an empty prompt. `run_ci(command, cwd)` (given) starts it: Claude Code found
with `shutil.which("claude")` (`claude.exe`, or the `claude.cmd` of an npm install on Windows), an argument list and
never `shell=True`, an empty `CLAUDE_CONFIG_DIR` so that your own `~/.claude` settings stay out of the run, and no
argument cmd.exe would read through a `.cmd` shim.

`parse_ci_output(stdout, schema=REVIEW_SCHEMA) -> CIResult` (`ok`, `data`, `reasons`, `cost_usd`, `session_id`):
strict JSON (no duplicate key, no `NaN`), then `validate` (`type`, `enum`, `required`, `additionalProperties`,
`items`, `maxItems`, `maxLength`; a bool is not an integer).

| Check | Reason |
|---|---|
| not JSON | `unvalidated_output:not_json` |
| not an object with `type` `result` | `unvalidated_output:not_a_result` |
| `is_error` not exactly `false` | `unvalidated_output:is_error` |
| `subtype` not `success` | `unvalidated_output:subtype:<subtype>` |
| no `structured_output` (the `result` text is never parsed instead) | `unvalidated_output:structured_output_missing` |
| `structured_output` against the schema | `unvalidated_output:schema:<where>:<what>` |

`mcp_config_errors(stream)`: `mcp_config_error:<name>:<type>` from the `init` event; no `init` event is
`unvalidated_output:no_init_event`, an unreadable list `mcp_config_error:?:unreadable`.

The tests also check:

- **`ci_command`.** The list is exactly the one printed above: the first element is the literal `claude`, the schema is
  compact JSON (`separators=(",", ":")`) and the budget is printed in its shortest form (`f"{budget:g}"`). The
  `ValueError` messages start with `schema_invalid` or `prompt_missing`. A prompt that is empty, blank or not a string,
  and a schema that is not a dict with `"type": "object"` (`None`, a list, `{}`, `{"type": "array"}`), are refused.
- **`validate(value, schema, where="$") -> list[str]`** returns one `<where>:<keyword>` per violation, empty when valid;
  `where` is `$`, `$.key` or `$.list[0]`. `required` is reported at the missing key (`$.findings:required`) and
  `additionalProperties` at the extra one (`$.approve_merge:additionalProperties`); a value that breaks `enum` and
  `maxLength` reports both. `None` or a wrong top-level type is `$:type`. `integer` refuses `1.0` and a bool; `number`
  takes an int or a float but not a bool, `NaN` or infinity. The subset also has `properties`, `minimum` and `maximum`;
  an object schema without `additionalProperties`, or with `true`, accepts other keys. Any other keyword (`pattern`,
  `$ref`, `oneOf`) or a schema that is not a dict is `<where>:schema_unsupported`, never silently skipped.
- **`parse_ci_output`.** It takes `str` or `bytes` (bytes that are not UTF-8, `None`, blank text, a truncated document
  and a plain-text error line are `not_json`; a JSON array is `not_a_result`). On any failure `ok` is false and `data` is
  `None`. `cost_usd` is `total_cost_usd` and `session_id` is `session_id`. A `structured_output` that is present but
  `null` is `schema:$:type`, not "missing"; when it is missing, that is the only reason, even if the `result` text holds
  valid JSON.
- **`mcp_config_errors(stream)`** takes a list of event objects or text with one JSON event per line (lines that are not
  JSON are skipped), reads the first `system`/`init` event and returns its `mcp_server_errors` (each `{name, type, ...}`)
  in order, `[]` when there are none. A list entry that is not an object is `mcp_config_error:?:unreadable`, like a
  `mcp_server_errors` that is not a list. `None`, `""` or a stream with no `init` event is `no_init_event`.

**The trap:** exit code 0. A run with two MCP servers skipped exited 0 live.

### Step 4 — Promise only what you can test

`lint_commitments(sow) -> list[Finding]` (`kind`, `clause`, `text`, `rewrite`, `reason` = `commitment:<kind>`).
Read the text as a reviewer would: NFKC, invisible characters and soft hyphens removed, a word cut at a line end
joined, markdown emphasis dropped, case folded.

| Kind | Flagged | Not flagged |
|---|---|---|
| `determinism` | deterministic, reproducible, identical outputs, the same answer every time, temperature 0 | "not deterministic", a regression run with tolerance bands |
| `model_for_term` | a named model with a term, a period, a year, "guaranteed", "remains" | a launch model with migrations within the notice |
| `absolute_behaviour` | always, never, every, all, 100 %, guaranteed, zero errors, about what the model produces | what a person does ("signed by a physician", "reviewed by Dr. Kaya") |
| `retention_without_exceptions` | nothing retained, stored, kept or logged; deleted immediately | the same with "except", "unless", "required by law", "flagged" |
| `missing_spend_cap` | a launch checklist without a spend, budget or monthly limit (or no checklist) | |
| `unreadable` | not text, or empty | |

The `model_for_term` rewrite names the model id, its "not sooner than" date from `model-lifecycle.json` and
`Config.deprecation_notice_days`. One clause gets one finding about the model.

The tests also check:

- **Clauses and ids.** A clause is a paragraph (a blank line or a heading ends it; wrapped lines are one
  clause) or one bullet or numbered line. It takes the id it begins with (`3.1`, `- 3.2`, `**3.3**`, a nested
  `3.3.1`); without one it is `<section>#<n>`, where the section is the heading's leading number without its
  dot (`## 3. Technology` gives `3`; `§` with no heading) and `n` counts every clause of the document from 1
  in reading order (so `3#5`, `3#7`). `1. item` has no clause id. `Finding.text` is the clause text; the
  finding for a missing spend limit has the clause `checklist` (`-` when the document has no launch checklist
  at all).
- **Order.** Findings follow the document; inside a clause: `determinism`, `model_for_term`,
  `absolute_behaviour`, `retention_without_exceptions`; `missing_spend_cap` comes last. A clause that already
  has a `determinism` or `model_for_term` finding gets no `absolute_behaviour` one (`3.1 Claude Sonnet 5.5 is
  always deterministic for the five-year term` gives `determinism` then `model_for_term`).
- **Reading.** Curly quotes are straight quotes, `_`, `*` and backticks are dropped, so `**guaranteed**` and
  `aren't **identical**` read as plain words. A negation that says the opposite (`not`, `no`, `non` or
  `never` directly before the word: `not deterministic`, `non-deterministic`, `aren't identical`) is not
  flagged. An absolute is excused only in the part of the sentence a person keeps: `The model never misses a
  serious case, and a physician reads the report` is still flagged. A checklist is a section whose heading
  says launch, go-live or checklist, and it needs a spend, budget or monthly limit or cap in it: `Rate
  limits` or a spend limit under another heading (`## Services`) do not count.
- **Rewrites.** Every finding has a non-empty `rewrite`. The `determinism` rewrite names `2026-10-21` and
  `temperature, top_p and top_k`; the `retention_without_exceptions` rewrite says `no period is stated`,
  `flagged session` and `2 years`; a model `model-lifecycle.json` does not know (`Claude Opus 6`) gets a
  `model_for_term` rewrite that says `not published` in place of a date. A statement of work that is `None`,
  a number, `bytes`, empty or blank gives the one finding `commitment:unreadable`.

### Step 5 — ADR-007 and the memo to Oren

Copy `starter/adr/ADR-007-rollout-lifecycle.md` and `MEMO-007-statement-of-work.md` and fill them in. Score them
against [`rubric.md`](rubric.md), then compare with `solution/adr/`.

### What the tests expect

| Finding | Reason |
|---|---|
| pilot machine | mode `auto` from `user`; `repo_cannot_impose:permissions.defaultMode` |
| other machine | the same reason, no `permissions.defaultMode` value: mode `auto` (built-in, interactive), `default` with `interactive=False` |
| CI runner, untrusted | the fork's `SessionStart` hook kept; `awaiting_trust:permissions.allow`; no hook with `bare`; no project `env` with `sources=("user",)` |
| Tomasz's draft | `managed_missing:deny:Read(data/phi)` (its `./` rule holds from one directory only), `managed_missing:deny:Edit(data/phi)`, 13 tools without the hook, `managed_missing:phi_hook_on_failure_block` |
| the recorded review | `ok`, verdict `pass`, $0.00043842 |
| the recorded `init` event | `mcp_config_error:safety-db:unknown_type`, `mcp_config_error:tracker:url_missing_type` |
| Oren's draft | 3.1 `model_for_term`, 3.2 `determinism`, 3.3 and 3.4 `absolute_behaviour`, 4.2 `retention_without_exceptions`, `missing_spend_cap`; 2.2 and 3.5 unflagged |

### Check

```bash
uv run pytest labs/lab-07-rollout-lifecycle/starter                 # 1871 passed, 1 skipped (the symlink test)
uv run pytest -m live labs/lab-07-rollout-lifecycle/starter         # live: needs ANTHROPIC_API_KEY and claude, about $0.004 (labs 1 to 7)
cd labs/lab-07-rollout-lifecycle/starter
uv run python -m verdanne rollout                                   # settings per machine, both managed files, CI output, the SOW, offline
uv run python -m verdanne ci                                        # live: needs ANTHROPIC_API_KEY and claude, about $0.0004
cd ../../..                                                         # back to ccar-p, so that the block can run again
```

```powershell
Set-Location (git rev-parse --show-toplevel); Set-Location claude-certifications\ccar-p   # from anywhere in the clone
uv run pytest labs/lab-07-rollout-lifecycle/starter; uv run pytest -m live labs/lab-07-rollout-lifecycle/starter
Push-Location labs\lab-07-rollout-lifecycle\starter
uv run python -m verdanne rollout; uv run python -m verdanne ci
Pop-Location                                                    # back in ccar-p: the block runs again as it is
```

The live check runs `--bare`, which authenticates with `ANTHROPIC_API_KEY` only, never with a Claude subscription
login or `CLAUDE_CODE_OAUTH_TOKEN`; `python -m verdanne ci` gives the run an empty `CLAUDE_CONFIG_DIR` and finds
`claude` with `shutil.which`. Check first: `claude --version`.

On the live CLI (17 Dec 2026, Claude Code 2.1.351, Haiku 5.5, an empty `CLAUDE_CONFIG_DIR` per run, `--settings`
standing in for managed settings; 20 runs, about $0.018 in all):

- **A project's auto mode is ignored.** `defaultMode: auto` in the project file: the `init` event of a `claude -p`
  run said `permissionMode: default` (the built-in mode of `-p`; an interactive session starts in `auto` since
  2.1.283, which these runs could not show). The same value through `--settings`: `auto`.
- **A deny rule held under every spelling tried.** `data/phi/AE-0001.txt`, `DATA/PHI/AE-0001.TXT` and
  `data/./x/../phi/...` were refused ("File is in a directory that is denied by your permission settings") and
  listed in the result's `permission_denials`; a Grep for the secret from the project root found nothing; the model
  then tried `rg --no-ignore` in Bash, which `-p` refused for want of approval. A logging PreToolUse hook was not
  called for the denied read in that one run; the docs say a hook's exit 2 stops a call before permission rules are
  evaluated and that deny rules are evaluated whatever a hook returns, so neither depends on the other.
- **The hook blocks, but only if its own failure blocks.** The guard blocked `DATA/PHI/AE-0001.TXT` with its stderr
  shown to the model. A hook that crashes (exit 1) let the PHI line be read; the same hook with `"onFailure":
  "block"` stopped it.
- **`--bare` drops hooks from the user, project and `--settings` files, not rules, not `env`.** With `--bare`, the
  guard passed in `--settings` did not run and the PHI line was read; a deny rule still refused it. A managed hook
  under `--bare` is neither documented nor verified, so the CI job's PHI protection rests on the deny rule and on
  `--allowedTools Read,Grep,Glob`. A variable set in the project's `env` reached the session's Bash
  under `--bare`, and not under `--bare --setting-sources user`.
- **JSON out, exit 0 either way.** `--output-format json --json-schema`: `structured_output` present, $0.00044. Two
  broken `--mcp-config` entries: `mcp_server_errors` with `unknown_type` and `url_missing_type`, `mcp_servers` empty,
  exit code 0.

Not verified live: a managed-settings file installed on a machine (no administrator rights; `--settings` is the
scope just below it); whether a managed hook runs under `--bare`; auto mode's own decisions and the start mode of an
interactive session (the runs were `-p`); the Windows managed file and its `//**/data/phi/**` deny rule on a real Windows machine; a symlink into
`data/phi` (tested offline only, and skipped where the system refuses to create a link); any Messages API call (the
temperature 400 is the docs' and the earlier labs').

## Going further

- **Plugins instead of copied files.** Package the hook and the review skill as a plugin in a Verdanne marketplace:
  what makes the 320 machines pick up a fix (the plugin's version: a machine keeps the version it has until the version
  string changes, and a commit SHA is the version when none is set), and what pins them?
- **A sandbox for the shell.** Deny `data/phi` at the filesystem level for Bash: what does it cover that the hook
  does not, and what does it cost on Windows? Bash sandboxing runs on macOS, Linux and WSL2, not on native Windows.
- **Deprecation drill.** Write the runbook for the day Anthropic announces Sonnet 5.5's retirement: who reads the
  notice (the deprecations page and an email, at least 60 days ahead), which evaluation runs, what Oren receives and
  when.
- **Auto mode.** Should the 320 machines start in it? Weigh `permissions.disableAutoMode` against the prompts it brings
  back, and say which of this lab's controls would still hold with and without it.
- **On your own project:** which rule do you rely on a CLAUDE.md line or a project file for, and what would enforce
  it if the model forgot it or a contributor changed it?

## What the exam asks about this

Settings scopes and precedence, and what a repository cannot impose; deny rules and hooks over instructions; hook
exit codes and failure; headless CI with `--bare`, JSON output checked before use, MCP errors in session metadata;
plugin versioning for distribution; model deprecation notice and "not sooner than" dates; non-determinism; data
retention exceptions; commitments measured against an agreed set. The revision sheets of **D6** and **D7** in the
training by domain cover the facts.

Docs: [Settings](https://code.claude.com/docs/en/settings) · [Permissions](https://code.claude.com/docs/en/permissions) ·
[Hooks](https://code.claude.com/docs/en/hooks) · [Headless](https://code.claude.com/docs/en/headless) ·
[Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) (all read 17 Dec 2026)
