# ADR-007 — What Verdanne enforces centrally for Claude Code, and what the Safety Desk promises its sponsors

- **Status:** proposed
- **Date:** 2027-02-26 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Tomasz Wójcik (platform engineering), Soren Lund (security
  architect), Ngozi Adeyemi (DPO), Hamid Rahimi (FinOps). **Informed:** Oren Vale (Quillmoor Therapeutics), the 320
  developers.

## Context

The pilot team's `.claude/settings.json` set `"defaultMode": "auto"`; it seemed to work for them because each had
also set auto in their own user settings, and on every other machine the session started in `default`. The only
thing keeping PHI out of sessions was a CLAUDE.md line, "never read data/phi"; on 22 February, after a compaction, a
session read `data/phi/AE-0007.txt`. On 19 February the review job ran `claude -p` on a contributor's fork without
`--bare`, so the fork's own settings and hooks ran on our runner. Oren's draft statement of work promises
determinism, one model for five years, behaviour that never fails, and no retention.

## Requirements stated

- PHI never reaches a Claude Code session, whatever the model remembers or the repository says (Ngozi; the BAA).
- A repository cannot widen what a developer's session may do; a developer may narrow it.
- A CI job on a checkout Verdanne did not write runs nothing from that checkout, and nothing uses its output unchecked.
- The statement of work promises only what Verdanne can measure, report and keep for five years.

## Options

1. **Rules in CLAUDE.md**, as in the pilot.
2. **Rules in the project's `.claude/settings.json`.**
3. **Managed settings** with deny rules only.
4. **Managed settings with deny rules and a PreToolUse hook** registered with `"onFailure": "block"`.
5. For CI: `claude -p` as is; `--bare`; `--setting-sources user`; both, with `--output-format json --json-schema`.
6. For the SOW: sign as drafted with a disclaimer; rewrite each clause into something measured.

## Decision

**Option 4, option 5 with both flags, option 6 with rewrites.**

- `managed-settings.json`, deployed by Tomasz to the 320 machines by MDM: `deny` `Read(./data/phi/**)` and
  `Edit(./data/phi/**)`; a PreToolUse hook on `Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell`
  running `phi_guard.py` from a directory only administrators can write, `timeout` 10 s, `onFailure` `block`.
  `check_managed` runs in the deployment pipeline and fails it on any `managed_missing:*`.
- `phi_guard.py` blocks with exit 2 (`phi_path_blocked`) every path that is, after making it canonical, at or under
  `data/phi`, under 22 spellings tested, every glob that names it, every search started between the project root and
  it, every shell word with a `phi` segment; input it cannot read is a block (`hook_input_unreadable`), never exit 1.
- Not taken now: `allowManagedPermissionRulesOnly` and `allowManagedHooksOnly`. A deny already wins over any allow
  from any file, and the hook runs whatever other hooks exist; the two switches would also remove every team's own
  rules and hooks. `disableBypassPermissionsMode` is not needed for PHI: deny rules hold in bypassPermissions too.
- The pilot's `defaultMode` is removed from the project file (it never applied). Developers who want auto set it in
  their user settings; the PHI rule holds in every mode.
- CI: `ci_command` builds `claude --bare --setting-sources user -p ... --output-format json --json-schema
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
  project or local settings" (settings page, 17 Dec 2026), seen live: `permissionMode: default`. And a project file
  is written by whoever writes the repository, a contributor's fork included.
- **Deny rules alone:** they did block every spelling we tried live (case, `..`), and the Grep from the project root;
  but `Bash` "can still read denied files" by other means, and Read and Edit rules cover only their tools. The hook
  covers the shell and the spellings the rule does not see; the rule covers the searches the hook leaves.
- **A hook without `onFailure: block`:** exit 1 or a crash "is a non-blocking error" and the call goes ahead. Seen
  live: a crashing hook, the PHI file read; the same hook with `onFailure: block`, the read blocked.
- **`claude -p` as is:** "runs the hooks in a project's `.claude/settings.json` and connects the MCP servers in its
  `.mcp.json`, even in a folder you've never trusted" (headless page).
- **`--bare` alone:** it skips hooks, skills, CLAUDE.md and `.mcp.json`, but "The project's `env` block and helpers
  such as `awsAuthRefresh` in its settings files still apply" (permissions page). Seen live: a variable set in the fork's `env` reached the session's Bash under
  `--bare`, and not under `--bare --setting-sources user`.
- **`--setting-sources user` alone:** it reads "neither the project's settings files nor its `.mcp.json`", the
  page does not say it skips CLAUDE.md or the project's skills, which `--bare` does: we take both flags rather than
  test which of the fork's texts would still steer the review.
- **Parsing the text:** "Before your script uses `structured_output`, check that the field is present"; a run that
  ends on `error_max_turns` or `error_max_budget_usd` has no valid structured output.
- **The SOW as drafted:** "Even with temperature set to 0, the results will not be fully deterministic" (glossary),
  and temperature is removed from current models (400); "at least 60 days' notice before retirement", Sonnet 5.5
  "not sooner than September 28, 2027"; retention "where required by law or where it has been flagged ... up to 2
  years"; "always" and "never" about a model cannot be measured, only a rate can.

## Consequences

- A developer who wants auto mode sets it once in user settings; the 320 machines start in `default`.
- The hook blocks some harmless commands (`echo data`, `ls data`): fail closed, by design. Its false blocks are
  reported to Tomasz and the hook updated, never disabled; `disableAllHooks` in a user file cannot turn off a managed
  hook.
- Out of reach of both controls: a program Claude runs that opens files itself, and `grep -r .` from the project
  root. Covered by the machine: no PHI extract outside the HIPAA environment from 1 March (Ngozi), so `data/phi`
  should be empty on developer machines; the hook and rule are the second line, not the only one.
- The CI review cannot use the repository's skills or CLAUDE.md; what it needs goes in the prompt or in
  `--append-system-prompt`.
- Owners: Tomasz (managed file, hook, deployment check), Yuki Tanaka (re-reading the deprecation page, the paired
  evaluation at each model change), Hamid (spend limits).
- Not verified live: a managed-settings file installed on a machine (no admin rights; `--settings` stood in for it,
  whose precedence is the closest below); whether a managed hook runs in `--bare` (a `--settings` hook does not).

## Review trigger

A new PHI location; a Claude Code release that changes a default (`--bare` "will become the default for `-p`"); a
deprecation notice for a model named in the SOW; a new sponsor contract; any read of PHI the hook did not block.
