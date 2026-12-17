# Lab 7 — Rollout and lifecycle: enforce centrally what must hold unattended, and promise only what you can test

**Exam domains:** D7 Developer Productivity and Operational Enablement (8 %), with D6 Stakeholder Communication and
Lifecycle Management (7 %).
**Time:** about a day (5 h of code, 1 h 30 for the ADR and the memo). **API cost:** the self-check is offline and
free; the optional live check, one headless review with Claude Code on Haiku 5.5, costs about $0.0003 (measured 17
Dec 2026). The live check needs [Claude Code](https://code.claude.com/docs/en/setup) on your PATH.

## The situation

Friday 26 February 2027. Tomasz Wójcik, who leads platform engineering, rolls Claude Code out to Verdanne's 320
developers on Monday. Four things went wrong in the pilot:

- **The pilot team's mode did nothing elsewhere.** Their `.claude/settings.json`, committed to the safety-desk
  repository, says `"defaultMode": "auto"`. Every pilot developer saw auto mode; every developer in another team saw
  the usual prompts.
- **22 February.** The repository's CLAUDE.md says "never read data/phi". After a long session was compacted, the
  session read `data/phi/AE-0007.txt`, a PHI extract (protected health information).
- **19 February.** The CI review job ran `claude -p` on a contributor's fork, without `--bare`. The fork carried its
  own `.claude/settings.json`, with a `SessionStart` hook.
- **Oren Vale's draft statement of work** (Quillmoor Therapeutics, signature 1 March) promises "deterministic answers
  (temperature set to 0)", "Claude Sonnet 5.5 for the five-year term", narratives that "always cite" their sources, a
  triage that "never misses a serious case", "no Sponsor data is retained", and has no spend limit in its launch
  checklist.

**Scopes** are the files Claude Code reads settings from: **managed** (installed by an administrator, for every user
of the machine), **cli** (`--settings` on the command line), **local** (`.claude/settings.local.json`, not committed),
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
  such as permission rules merge across scopes. "`permissions.defaultMode` values `auto` and `bypassPermissions`
  don't take effect from project or local settings; set them in user or managed settings instead." Some keys are
  managed-only (`allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`); `denyInsteadOfPrompting`: "A repository
  can't set it". In a folder nobody trusted, project `allow` rules wait; "`deny` and `ask` rules apply right away".
- "Rules are evaluated in order: deny, then ask, then allow ... An allow rule can't carve an exception out of a deny
  rule." "If a tool is denied at any level, no other level can allow it." A `Read` deny also blocks Edit and Write,
  and applies to Grep and Glob on a best-effort basis; Bash "can still read denied files". Deny rules "block in every
  mode, including `bypassPermissions`".
- A PreToolUse hook blocks with **exit code 2**. "Exit code 1 without valid JSON output is a non-blocking error ...
  To enforce a policy, use `exit 2`." A hook's own failure lets the call proceed unless the hook has
  `"onFailure": "block"`.
- "If you omit `--bare`, `claude -p` runs the hooks in a project's `.claude/settings.json` and connects the MCP
  servers in its `.mcp.json`, even in a folder you've never trusted." Under `--bare`, "The project's `env` block and
  helpers such as `awsAuthRefresh` in its settings files still apply"; `--setting-sources user` reads "neither the
  project's settings files nor its `.mcp.json`". `--bare` "will become the default for `-p` in a future release".
- With `--json-schema`: "Before your script uses `structured_output`, check that the field is present." MCP servers
  that could not be read are listed in `mcp_server_errors` of the `system`/`init` event.
- "For publicly released models, Anthropic gives at least 60 days' notice before retirement." Sonnet 5.5: tentative
  retirement "Not sooner than September 28, 2027". "Even with temperature set to 0, the results will not be fully
  deterministic"; temperature is removed from current models (400). "Even with ZDR or HIPAA arrangements in place,
  Anthropic may retain data where required by law or where it has been flagged ... up to 2 years."

**Where the facts differ from the plan of these labs:** the plan named `--bare` for untrusted checkouts; live, a
variable from the fork's `env` block still reached the session under `--bare`, so the CI command adds
`--setting-sources user` too. The plan had a missing `allowManagedHooksOnly` and similar switches as defects of the
managed file; `check_managed` requires only what the PHI rule needs (deny rules, the hook on every tool, `onFailure:
block`), and the ADR chooses the switches. The hook is a fifth module, `phi_guard.py`, runnable alone, and `ci.py`
holds step 3. Recorded outputs come from Claude Code 2.1.351, not from the Messages API.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-07-rollout-lifecycle/starter       # 826 passed, 285 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-07-rollout-lifecycle/starter
```

The 826 that pass are labs 1 to 6's tests (your starting point is lab 6's solution) and one "good day" test on the
data. Read the new shared data in `ccar-p/data/`:

- `settings-layers/pilot-machine.json`, `other-machine.json`, `ci-runner.json`: the five scopes one machine read,
  and whether the folder was trusted.
- `ci-outputs.json`: recorded live on 17 Dec 2026 with Claude Code 2.1.351 and Haiku 5.5, local paths replaced: a
  headless review with `--json-schema`, the `init` event of a run with two broken MCP entries, the stdin a PreToolUse
  hook received, and the `permission_denials` of a denied read.
- `model-lifecycle.json`: the retirement dates, the minimum notice, the removed parameters, the retention exceptions,
  with their sources and the date they were read.
- `sow-draft.md`: Oren's draft. **Fictional teaching data.**

Then `starter/rollout/managed-settings.json` (Tomasz's draft) and the stubs in `starter/verdanne/rollout.py`,
`phi_guard.py`, `ci.py` and `commitments.py`.

## By the end you can

- **resolve** the settings a session really runs with, and say which file a repository cannot override;
- **enforce** a data rule with managed deny rules and a hook that fails closed, under every spelling of a path;
- **run** Claude Code in CI on code you did not write, and **check** its JSON before anything uses it;
- **rewrite** a contract's promises into what the platform lets you measure and keep.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Which file wins

`resolve(layers, trusted=True, bare=False, sources=("user", "project", "local")) -> Effective` (`values`: dotted key
-> (value, scope), `rules`: `Rule(kind, rule, scope)`, `hooks`: (event, matcher group, scope), `reasons`, `mode`).
`decide(effective, tool, target, project_dir) -> RuleDecision` (`outcome` deny, ask, allow or `mode`, `rule`,
`scope`, `reason`).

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

Path rules: `//abs`, `~/home`, `/` from the settings file, `./` from the project; a bare `dir/**` in deny or ask
matches at any depth. `Read` rules cover Read, Grep, Glob; a Read deny also Edit, Write, MultiEdit; `Edit` rules
cover Edit, Write, MultiEdit, NotebookEdit. Names compare case-folded, after `..` and `\` are resolved.

**The trap:** the pilot's auto mode came from each developer's own user settings, not from the repository.

### Step 2 — Managed settings and a hook that fails closed

`phi_guard.py` (standard library only, deployed alone): `canonical(raw, project_dir)` (absolute, case-folded, `\` to
`/`, `..` resolved, links followed, NFKC, invisible characters removed, trailing dots and spaces and `::$DATA` dropped,
`\\?\`, `/c/`, `file://`, `/proc/self/cwd` prefixes read; `None` if unreadable), `decide(event, project_dir) ->
GuardDecision(block, reason, path)`, `main(stdin, stderr, environ) -> exit code` (`CLAUDE_PROJECT_DIR`, else the
event's `cwd`).

| Input | Exit | Reason |
|---|---|---|
| a file tool's path at or under `data/phi`, after `canonical` | 2 | `phi_path_blocked` |
| a glob naming the root (`data/p*i/x`, `DATA/*/x`, `data/**`) | 2 | `phi_path_blocked` |
| a Grep or Glob `path`, or a shell word, between the project root and `data/phi` (`data`) | 2 | `phi_path_blocked` |
| a shell word with a `phi` segment (`cd data && cat phi/x`), Bash and PowerShell | 2 | `phi_path_blocked` |
| no JSON, no tool, no project, a missing or non-string path, `$'...'`, `eval`, `base64`, `\xNN`, broken quotes | 2 | `hook_input_unreadable` |
| anything else | 0 | |

`check_managed(settings) -> reasons`: `managed_missing:deny:Read(data/phi)`, `managed_missing:deny:Edit(data/phi)`
(a Read deny does not cover NotebookEdit), `managed_missing:phi_hook:<tool>` for each of Read, Edit, Write,
MultiEdit, NotebookEdit, Grep, Glob, Bash, PowerShell (a PreToolUse command hook whose command or args end in
`phi_guard.py`; a matcher is a list of exact names, or an unanchored regular expression if it
holds any other character, as on the hooks page), `managed_missing:phi_hook_on_failure_block`, `managed_disables_hooks`,
`settings_malformed:*`. Then fix `starter/rollout/managed-settings.json` until it returns nothing.

**The trap:** exit 1. It reads like "error", and the call goes ahead.

### Step 3 — Headless CI

`ci_command(prompt, schema, trusted_checkout=False) -> argv`: `claude --bare --setting-sources user -p <prompt>
--output-format json --json-schema <schema> --model <Config.ci_model> --max-budget-usd <Config.ci_max_budget_usd>
--permission-mode dontAsk --allowedTools Read,Grep,Glob`; the first three words after `claude` are dropped only when
`trusted_checkout is True`; `ValueError` `schema_invalid` if the schema does not describe an object.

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

### Step 5 — ADR-007 and the memo to Oren

Copy `starter/adr/ADR-007-rollout-lifecycle.md` and `MEMO-007-statement-of-work.md` and fill them in. Score them
against [`rubric.md`](rubric.md), then compare with `solution/adr/`.

### What the tests expect

| Finding | Reason |
|---|---|
| pilot machine | mode `auto` from `user`; `repo_cannot_impose:permissions.defaultMode` |
| other machine | mode `default`; the same reason |
| CI runner, untrusted | the fork's `SessionStart` hook kept; `awaiting_trust:permissions.allow`; no hook with `bare`; no project `env` with `sources=("user",)` |
| Tomasz's draft | `managed_missing:deny:Edit(data/phi)`, 7 tools without the hook, `managed_missing:phi_hook_on_failure_block` |
| the recorded review | `ok`, verdict `pass`, $0.00043842 |
| the recorded `init` event | `mcp_config_error:safety-db:unknown_type`, `mcp_config_error:tracker:url_missing_type` |
| Oren's draft | 3.1 `model_for_term`, 3.2 `determinism`, 3.3 and 3.4 `absolute_behaviour`, 4.2 `retention_without_exceptions`, `missing_spend_cap`; 2.2 and 3.5 unflagged |

### Check

```bash
uv run pytest labs/lab-07-rollout-lifecycle/starter                 # 1111 passed
uv run pytest -m live labs/lab-07-rollout-lifecycle/starter         # live: needs ANTHROPIC_API_KEY and claude, about $0.004 (labs 1 to 7)
cd labs/lab-07-rollout-lifecycle/starter
uv run python -m verdanne rollout                                   # settings per machine, managed file, CI output, the SOW, offline
uv run python -m verdanne ci                                        # live: needs ANTHROPIC_API_KEY and claude, about $0.0003
```

```powershell
uv run pytest labs/lab-07-rollout-lifecycle/starter; uv run pytest -m live labs/lab-07-rollout-lifecycle/starter
cd labs\lab-07-rollout-lifecycle\starter; uv run python -m verdanne rollout; uv run python -m verdanne ci
```

The live check runs `--bare`, which authenticates with `ANTHROPIC_API_KEY` only, never with a Claude subscription
login.

On the live CLI (17 Dec 2026, Claude Code 2.1.351, Haiku 5.5, an empty `CLAUDE_CONFIG_DIR` per run, `--settings`
standing in for managed settings; 20 runs, about $0.018 in all):

- **A project's auto mode is ignored.** `defaultMode: auto` in the project file: the `init` event said
  `permissionMode: default`. The same value through `--settings`: `auto`.
- **A deny rule held under every spelling tried.** `data/phi/AE-0001.txt`, `DATA/PHI/AE-0001.TXT` and
  `data/./x/../phi/...` were refused ("File is in a directory that is denied by your permission settings") and
  listed in the result's `permission_denials`; a Grep for the secret from the project root found nothing; the model
  then tried `rg --no-ignore` in Bash, which `-p` refused for want of approval. A logging PreToolUse hook was not
  called for the denied read: the rule decides before hooks run.
- **The hook blocks, but only if its own failure blocks.** The guard blocked `DATA/PHI/AE-0001.TXT` with its stderr
  shown to the model. A hook that crashes (exit 1) let the PHI line be read; the same hook with `"onFailure":
  "block"` stopped it.
- **`--bare` drops hooks, not rules, not `env`.** With `--bare`, the guard passed in `--settings` did not run and the
  PHI line was read; a deny rule still refused it. A variable set in the project's `env` reached the session's Bash
  under `--bare`, and not under `--bare --setting-sources user`.
- **JSON out, exit 0 either way.** `--output-format json --json-schema`: `structured_output` present, $0.00044. Two
  broken `--mcp-config` entries: `mcp_server_errors` with `unknown_type` and `url_missing_type`, `mcp_servers` empty,
  exit code 0.

Not verified live: a managed-settings file installed on a machine (no administrator rights; `--settings` is the
scope just below it); whether a managed hook runs under `--bare`; auto mode's own decisions; a symlink into
`data/phi` (tested offline only); any Messages API call (the temperature 400 is the docs' and the earlier labs').

## Going further

- **Plugins instead of copied files.** Package the hook and the review skill as a plugin in a Verdanne marketplace:
  what makes the 320 machines pick up a fix (the plugin's version), and what pins them?
- **A sandbox for the shell.** Deny `data/phi` at the filesystem level for Bash: what does it cover that the hook
  does not, and what does it cost on Windows?
- **Deprecation drill.** Write the runbook for the day Anthropic announces Sonnet 5.5's retirement: who reads the
  notice, which evaluation runs, what Oren receives and when.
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
