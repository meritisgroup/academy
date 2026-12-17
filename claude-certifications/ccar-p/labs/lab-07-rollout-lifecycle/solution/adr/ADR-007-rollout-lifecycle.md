# ADR-007 — What Verdanne enforces centrally for Claude Code, and what the Safety Desk promises its sponsors

- **Status:** proposed
- **Date:** 2027-02-26 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Tomasz Wójcik (platform engineering), Soren Lund (security
  architect), Ngozi Adeyemi (DPO), Hamid Rahimi (FinOps). **Informed:** Oren Vale (Quillmoor Therapeutics), the 320
  developers.

## Context

The pilot team's `.claude/settings.json` set `"defaultMode": "auto"`; that line did nothing (the settings page: auto
"doesn't take effect from project or local settings"). The pilot developers were in auto mode because each had also
set it in their own user settings. An interactive session starts in `auto` anyway since Claude Code 2.1.283 (permission
modes page, "Which mode a session starts in"); only `claude -p` and the Agent SDK start in `default`, which is what the
init event showed live. So the 320 machines will start in auto mode on Monday, with a classifier standing in for a
person's click. The only thing keeping PHI out of sessions was a CLAUDE.md line, "never read data/phi"; on 22 February, after a compaction, a
session read `data/phi/AE-0007.txt`. On 19 February the review job ran `claude -p` on a contributor's fork without
`--bare`, so the fork's own settings and hooks ran on our runner. Oren's draft statement of work promises
determinism, one model for five years, behaviour that never fails, and no retention.

## Requirements stated

- PHI never reaches a Claude Code session, whatever the model remembers or the repository says, and in every
  permission mode, auto included (Ngozi; the BAA).
- A repository cannot widen what a developer's session may do; a developer may narrow it.
- A CI job on a checkout Verdanne did not write runs nothing from that checkout, and nothing uses its output unchecked.
- The statement of work promises only what Verdanne can measure, report and keep for five years.

## Options

1. **Rules in CLAUDE.md**, as in the pilot.
2. **Rules in the project's `.claude/settings.json`.**
3. **Managed settings** with deny rules only.
4. **Managed settings with deny rules and a PreToolUse hook** registered with `"onFailure": "block"`, the hook being
   (a) a deny-list of spellings of `data/phi`, or (b) an allowlist: it runs only what it fully understands.
5. For CI: `claude -p` as is; `--bare`; `--setting-sources user`; both, with `--output-format json --json-schema`.
   Run with `claude` found by `shutil.which`, never through a shell.
6. For the SOW: sign as drafted with a disclaimer; rewrite each clause into something measured.

## Decision

**Option 4 with the allowlist hook (b), option 5 with both flags, option 6 with rewrites.**

- `managed-settings.json` (Linux and macOS, guard in `/opt/verdanne/claude/`) and `managed-settings.windows.json`
  (guard in `C:\Program Files\ClaudeCode\verdanne\`, next to where Claude Code reads its Windows managed file; not
  `C:\ProgramData`, which Claude Code no longer reads and where Users may create files), deployed by Tomasz to the 320 machines by MDM: `deny`
  `Read(//**/data/phi/**)` and `Edit(//**/data/phi/**)`. A rule written `./data/phi/**` is relative to the directory
  the session started in (permissions page, "How path patterns match"), so it would not cover the project's folder from
  `src/`; `//**/` is anchored at the filesystem root and holds from any directory, in any checkout. One PreToolUse hook
  with matcher `*` (every tool, because the guard also refuses the tools it does not know, and a matcher that lists
  names leaves an MCP server or a future tool unhooked), `command` `python` with `args` `-I` and the guard's path (`-I`:
  isolated mode, so that a `PYTHONPATH` set through an `env` block cannot swap the standard library under the guard; no
  `python3`, which is not on a Windows PATH), `timeout` 10 s, `onFailure` `block`, which
  needs Claude Code 2.1.295 or later (hooks page): older clients ignore the key and a crashing hook lets the call
  through, so the rollout checks `claude --version` first. `check_managed` runs in the deployment pipeline and fails it
  on any `managed_*` reason: a hook counts only if it runs the guard (exact executable, one of the two administrator
  paths, each file against its own platform's, no `async`, `asyncRewake`, `if` or `shell`, a timeout of 1 to 60 s), a
  matcher that does not match every tool, a managed `env` that sets `PYTHONPATH` or `PATH`, a `!` rule, an allow rule
  on the PHI folder or `bypassPermissions` as the managed default mode are refused. Both folders that hold a guard are
  writable by administrators only (the Program Files default; the `/opt/verdanne/claude` owner is root): that is a
  deployment step the pipeline does not check.
- `phi_guard.py` is an **allowlist**. A Bash or PowerShell call runs only if every word is read the way the shell reads
  it and the command is one the lab needs (`git status|log|diff --stat|add|commit -q -m`, each command that lists file
  names with `-- ':(exclude,top)data/phi'` because tracked PHI files appear in `git status` and `git diff --stat`, `ls`, `pwd`, `cat`, `head`,
  `tail`, `wc`, `echo`, `python -m pytest|verdanne`, `uv run pytest`; in PowerShell `Get-Content`, `Get-ChildItem`
  without `-Recurse`...). Any `$`, backtick, brace, `;`, `|`, `&`, redirection, newline, wildcard or Bash backslash
  outside quotes, `bash -c`, `find -exec`, recursive `grep`, `tar`, `cp -r`, `git grep` is a refusal
  (`unsafe_construct`, `command_not_allowed`). Paths are resolved against the event's `cwd`, not the project root, and
  a `data/phi` segment anywhere in the resolved path, an alternate data stream, an 8.3 short name, a network share or a
  `/proc` path is `phi_path_blocked`, as is a drive-relative path (`C:data\phi\x`) and a Glob or Grep pattern whose
  braces expand to it (`data/{phi,x}/*`: Claude Code's own tools read braces). A tool the guard does not know (any MCP
  tool, REPL, LSP, the MCP resource tools, WebFetch of a `file://` URL) is `tool_not_allowed`. Input it cannot read, and every exception in the process
  (`BaseException`), is exit 2, never 1.
- Not taken now: `allowManagedPermissionRulesOnly` and `allowManagedHooksOnly`. A deny already wins over any allow
  from any file, and the hook runs whatever other hooks exist; the two switches would also remove every team's own
  rules and hooks. `disableBypassPermissionsMode` is not needed for PHI: deny rules hold in bypassPermissions too.
- **Auto mode.** Taken: nothing. `permissions.disableAutoMode: "disable"` in managed settings would remove auto from
  the Shift+Tab cycle and make the built-in start mode `default`, at the price of the productivity the pilot found
  and a prompt on every command. The PHI rule does not depend on the mode (deny rules and the hook run in auto too:
  an auto-mode classifier is a second reader of the model's intent, not a boundary), so Verdanne leaves auto
  available and revisits the switch if a control is found that does depend on a person's click. The pilot's
  `defaultMode` is removed from the project file (it never applied).
- CI: `run_ci` finds Claude Code with `shutil.which("claude")` (`claude.exe`, or the `claude.cmd` of an npm install on
  Windows, run from an argument list, never `shell=True`, and never with an argument cmd.exe would read), gives each
  run an empty `CLAUDE_CONFIG_DIR`, and `--bare` authenticates with `ANTHROPIC_API_KEY` only. `ci_command` builds `claude --bare --setting-sources user -p ... --output-format json --json-schema
  <REVIEW_SCHEMA> --model claude-haiku-5-5 --max-budget-usd 0.05 --permission-mode dontAsk --allowedTools
  Read,Grep,Glob`; the first two flags are dropped only for a checkout the caller declares trusted, with `True`
  exactly. `parse_ci_output` accepts a run only
  if it is a `result`, `success`, `is_error` false, with `structured_output` present and valid against the schema;
  the free text is never parsed instead. `mcp_config_errors` reads the init event of the stream: an MCP server
  skipped leaves the exit code at 0.
- SOW: the five rewrites of `lint_commitments` (memo MEMO-007), plus a monthly spend limit per sponsor workspace in
  the launch checklist.

## What rules each rejected option out

- **CLAUDE.md:** an instruction to the model, gone after compaction on 22 February; a hook runs before the tool
  whatever the model remembers.
- **Project settings:** "`permissions.defaultMode` values `auto` and `bypassPermissions` don't take effect from
  project or local settings" (settings page, 17 Dec 2026); a `-p` run's init event said `permissionMode: default`.
  And a project file is written by whoever writes the repository, a contributor's fork included.
- **Deny rules alone:** on Windows, Claude Code 2.1.351 refused every spelling we tried live (case, `..`) and a Grep
  from the project root found nothing; the docs do not promise case-insensitive matching on other systems, and say that
  "In Bash, some commands can still read or change a denied file" (a recursive `grep`, a script that opens it) while
  Read and Edit rules cover the file tools and the recognised file commands. The hook covers the shell and the
  spellings the rule does not see; the rule covers the searches the hook leaves (Grep and Glob on a best-effort basis).
- **A deny-list hook (a):** the first version of `phi_guard.py` looked for `phi` and `data/phi` in the words of a
  command. Reviewed on 17 Dec 2026, it let through `cat data/{phi,x}/f`, `x=ph; cat data/${x}i/f`, `bash -c`,
  `find -exec cat`, `grep -r .`, `tar`, PowerShell `gc ('data\'+'phi\x')`, a relative path from a session whose `cwd`
  is `data/phi`, every MCP file tool, and crashed (exit 1, so the call went ahead) on `\\?\` paths. The shell has more
  ways to build a path than a list of spellings holds; only "run what is fully understood" can fail closed.
- **A hook without `onFailure: block`:** exit 1 or a crash "is a non-blocking error" and the call goes ahead. Seen
  live: a crashing hook, the PHI file read; the same hook with `onFailure: block`, the read blocked. A hook that is
  registered but not enforcing is as bad: `async: true` (a background hook cannot block), an `if` filter, a command
  that only mentions `phi_guard.py` (`echo phi_guard.py`), a script under a writable path: `check_managed` refuses each.
- **`claude -p` as is:** "runs the hooks in a project's `.claude/settings.json` and connects the MCP servers in its
  `.mcp.json`, even in a folder you've never trusted" (headless page).
- **`--bare` alone:** it skips hooks, skills, CLAUDE.md and `.mcp.json`, but "The project's `env` block and helpers
  such as `awsAuthRefresh` in its settings files still apply" (headless page). Seen live: a variable set in the fork's `env` reached the session's Bash under
  `--bare`, and not under `--bare --setting-sources user`.
- **`--setting-sources user` alone:** it reads "neither the project's settings files nor its `.mcp.json`", the
  page does not say it skips CLAUDE.md or the project's skills, which `--bare` does: we take both flags rather than
  test which of the fork's texts would still steer the review.
- **Parsing the text:** "Before your script uses `structured_output`, check that the field is present"; a run that
  ends on `error_max_turns` or `error_max_budget_usd` has no valid structured output.
- **The SOW as drafted:** "Even with temperature set to 0, the results will not be fully deterministic" (glossary),
  and `temperature`, `top_p` and `top_k` are removed in API version 2026-10-21 (400 on any value; earlier versions
  already refuse a non-default value on Claude 4.7 and later); "at least 60 days' notice before retirement", Sonnet
  5.5 "not sooner than September 28, 2027"; Anthropic may retain data "where required by law" (no period stated) and
  keeps the inputs and outputs of a flagged session for up to 2 years; "always" and "never" about a model cannot be
  measured, only a rate can.

## Consequences

- The 320 machines start in auto mode (interactive sessions, 2.1.283 and later); `claude -p` jobs start in `default`.
  The PHI rule does not depend on either.
- The hook blocks every shell command that is not on its list (`find`, `grep -r`, `curl`, pipes and redirections, any
  MCP tool): fail closed, by design. The developers' usual work (git, tests, `ls`, `cat`) passes. Its false blocks are
  reported to Tomasz and the list extended after review, never disabled; `disableAllHooks` in a user file cannot turn
  off a managed hook.
- Out of reach of both controls: a program Claude runs that the allowlist lets through and that opens files itself (a
  test that reads `data/phi`), and a Grep or Glob from the project root, left to the deny rule. Covered by the machine:
  no PHI extract outside the HIPAA environment from 1 March (Ngozi), so `data/phi` should be empty on developer
  machines; the hook and rule are the second line, not the only one. A managed hook under `--bare` is neither
  documented nor verified: the CI review's PHI protection rests on the deny rule and `--allowedTools Read,Grep,Glob`.
- The CI review cannot use the repository's skills or CLAUDE.md; what it needs goes in the prompt or in
  `--append-system-prompt`.
- Owners: Tomasz (managed file, hook, deployment check), Yuki Tanaka (re-reading the deprecation page, the paired
  evaluation at each model change), Hamid (spend limits).
- Not verified live: a managed-settings file installed on a machine (no admin rights; `--settings` stood in for it,
  whose precedence is the closest below); whether a managed hook runs in `--bare` (a `--settings` hook does not).

## Review trigger

A new PHI location; a Claude Code release that changes a default (`--bare` "will become the default for `-p`"); a
deprecation notice for a model named in the SOW; a new sponsor contract; any read of PHI the hook did not block.
