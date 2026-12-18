# Lab 2 — A tool's name, description and errors are the agent's only map

**Exam domain:** D2 Tool Design & MCP Integration (18 %) — *design tool interfaces with clear descriptions and
boundaries, return structured errors, scope tools per agent, and configure MCP servers without secrets*.
**Time:** about 5 h 30, the ADR included. **API cost:** less than 1 cent for the live test; about 5 cents more for
the full tool-choice measurement and 5 to 10 cents for the optional assistant runs. The self-check tests are
offline and free.

**Live tests:** `-m live` on this starter also runs one live test from each of lab 1, at the cost its
README gives; add `-k lab02` to run this lab's alone.

## The situation

Monday 4 January 2027, 11:30. Over the holidays Ravi, Kestrel's lead developer, grew the tool catalogue to
**14 tools** for three agents: intake (the tenant-facing assistant), scheduling and reporting. Every agent gets
all 14. This morning:

- **09:40-10:00:** the repairs database timed out for 20 minutes. Ravi's `search_repairs` catches the timeout and
  returns an empty list. Owen Pryce, who has **three** open repairs (RR-30412, RR-30418, RR-30425), was told the
  assistant "cannot see any repairs on your record", and the desk ticket says the same.
- `search_repairs` and `lookup_repairs` differ by one word. `get_data` runs any SQL; `fetch_url` reaches any
  address. Errors come back as `"Operation failed"`.
- On **40 logged** intake requests (`ccar-f/data/tool-choice-cases.json`), the agent picked the wrong tool
  **9 times**. Ravi's fix: a line in the system prompt ("always look them up first with `search_repairs`") and
  `tool_choice: {"type": "any"}` "so it never answers without a tool".
- Hana, the data protection officer, asks why the maintenance system's bearer token is in the repository: it is
  committed in `mcp/.mcp.json`, the team's MCP (Model Context Protocol) configuration for Claude Code. (In the lab
  the file sits in `mcp/` so that the tests can find and scan it; in a real repository Claude Code reads
  `.mcp.json` at the **project root**, so the same file would live there.)

Priya, Kestrel's head of digital, wants ADR-002 by Tuesday: **"Which tools does each agent get, how do they
fail, and where do they come from?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                                  # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-02-tool-catalogue/starter         # 97 passed, 129 failed: lab 1's tests still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-02-tool-catalogue/starter
```

`starter/` is lab 1's solution, plus Ravi's changes and the stubs you fill in:

| File | What it holds |
|---|---|
| `kestrel/catalogue.py` | `OLD_CATALOGUE` (Ravi's 14 tools) and `OLD_ROLE_TOOLS`; to write: `CATALOGUE`, `ROLE_TOOLS`, `tools_for`, `lint_catalogue` |
| `kestrel/tool_errors.py` | the four `CATEGORIES`; to write: `tool_error` |
| `kestrel/secret_scan.py` | to write: `scan_for_secrets` |
| `kestrel/tools.py` | lab 1's four tools plus Ravi's `search_repairs` and `lookup_repairs`; `Backend(repairs_online=False)` replays the outage |
| `kestrel/assistant.py` | lab 1's loop, with Ravi's prompt line and `tool_choice: any` |
| `kestrel/tool_choice.py` | the measuring instrument: which tool the model calls first, per catalogue and prompt (ready, live) |
| `mcp/.mcp.json` | the team's MCP configuration, with the literal token |
| `docs/adr/ADR-002-tool-catalogue.md` | the ADR you write; ADR-001 is lab 1's |
| `ccar-f/data/` (shared) | new: `repairs.json` (the maintenance system), `requests-2027-01.json` (R-2101 to R-2103), `tool-choice-cases.json` (the 40 logged requests) |

If you have a key, see Ravi's fix for yourself: `uv run python -m kestrel R-2101` from `starter/` (live, free)
ends in `BadRequestError: 400 tool_choice: type "tool" and "any" are not supported for this model.`

## By the end you can

- lint a tool catalogue for what misleads a model: short descriptions, no "when to use", overlapping pairs,
  too many tools for one agent, a parameter that accepts anything;
- measure which tool a model picks, and tell a description problem from a prompt problem;
- return tool errors a model can act on (category, retry flag, next step), and an empty result that is not an error;
- commit an MCP configuration that names its secrets instead of holding them.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A catalogue the model can tell apart, and a linter

Write `lint_catalogue(tools, roles) -> list[Finding]` (`Finding(code, subject, detail)`), then the new
`CATALOGUE`. The linter reads only what the model reads: name, description, schema.

| `Finding.code` | `subject` | When |
|---|---|---|
| `too_short` | the tool | fewer than 3 sentences of 3 words or more (the docs: "at least 3-4 sentences") |
| `no_when_to_use` | the tool | the description lacks "Use when" **or** lacks "Do not use" |
| `overlap` | `a/b`, sorted | the two descriptions share more than 60 % of their words (token Jaccard: words in common divided by words in either) |
| `too_many_tools` | the role | more than `MAX_TOOLS_PER_ROLE` (5) tools, not counting `CROSS_ROLE_TOOL` (`escalate_to_human`) |
| `unconstrained_parameter` | `tool.parameter` | a parameter whose name says url, uri, link, sql, query or path, with no `enum`, `const` or `pattern`, nested ones included |

A tool that is not an object, or has no description, is reported, never skipped (as `too_short`). `roles` maps a role
name to a list of tool names. The tests also check the new catalogue as a whole: `lint_catalogue(CATALOGUE,
ROLE_TOOLS)` is `[]`; `ROLE_TOOLS` has exactly the keys `intake`, `scheduling` and `reporting`; every name in it is
a tool of `CATALOGUE`, and every tool of `CATALOGUE` is in at least one role. The new catalogue replaces
`get_data` and `fetch_url` (suggested: `count_repairs` and `list_overdue_repairs` with enums and no SQL,
`load_policy_document` with an enum of document ids; the tests name none of these), and the pair with
**`find_open_repairs_for_tenant`** and **`get_repair_by_reference`**, which the tests do require and which
should each say when to use the other. The four old tools must be gone. Parameter names are matched
case-insensitively by the linter (`Query` counts as `query`). Every tool `strict: true`, every object
`additionalProperties: false` (strict tool use makes the model's tool inputs match the schema exactly; the
[structured-outputs page](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) caps a request at 20 strict
tools and 24 optional parameters, read on 17 December 2026).

The trap is the next step: the descriptions were not what made the model pick wrong.

### Step 2 — Measure the choice before you blame the model

Remove Ravi's line from `SYSTEM` (the test checks that no lookup tool is named in it) and the forced
`tool_choice` (the tests accept a request with no `tool_choice` or with `auto`, nothing else). Then, if you have a key, measure: `uv run python -m kestrel.tool_choice --grid` runs the 8 most
ambiguous logged requests on Haiku 5.5 with four combinations of catalogue and prompt (live, about 1 cent). Which
change moved the accuracy? Write the answer in your ADR with the numbers.

The docs also say to consolidate related operations into fewer tools (one tool with an `action` parameter rather
than `create_pr`, `review_pr`, `merge_pr`). That is not a contradiction with splitting `get_data`: consolidate
actions on one resource; split a tool whose input can be anything.

### Step 3 — Errors that say what happened, and what to do

Write `tool_error(category, message, retryable, next_step) -> dict`. It returns the JSON body of a `tool_result`
sent with `is_error: true`, and raises `ValueError` on anything it cannot vouch for: a category not in the table,
a `retryable` that is not a boolean, `retryable=True` on anything but `transient` (the same call would fail the
same way), an empty message or next step. The body is exactly `{"category", "retryable", "message", "next_step"}`, and
every error `content` that the loop sends is that body as JSON, so a model (and a test) can read `category`.

| `category` | Example | `retryable` |
|---|---|---|
| `transient` | the repairs database timed out | `True` |
| `validation` | a reference that does not exist, or is not `RR-` and five digits | `False` |
| `business` | a booking above the £1,500 limit | `False` |
| `permission` | another tenant's repair, or a lookup before verification | `False` |

Then use it everywhere a tool can fail:

- `find_open_repairs_for_tenant` returns `{"tenant_id": ..., "open_repairs": [...]}` with only `reference`,
  `trade`, `status`, `appointment`, `summary` (no database row ids); `[]` when the tenant has none; a `transient`
  error, never `[]`, when the database does not answer.
- `get_repair_by_reference` normalises the reference (`" rr-30418 "` is RR-30418, and the result's `reference` is the
  normalised one); unknown or malformed is `validation` (only case and surrounding spaces are forgiven: `rr 30418`
  is malformed); another tenant's repair is `permission`, with nothing of the repair in the message. Every error
  here has `retryable` false and a `next_step`.
- The gate's denials (lab 1) become structured: `unknown_tool` and `malformed_input` are `validation`,
  `not_verified`, `other_tenant` and `verification_locked` are `permission`, `over_limit` is `business`.
- **Two more rules for the gate, because verification is itself a secret to guess.** A date of birth can be tried
  31 times in one model turn (one message can hold any number of `verify_tenant` calls). So `ConversationState`
  counts `failed_verifications`; once three have failed (`failed_verifications >= 3`; the first three guesses are
  still answered, the fourth is not), `verify_tenant` is denied **unread** with the reason `verification_locked` (category `permission`), even when the next answer would be right. The turn then ends in
  **`escalated/verification_locked`** with one desk ticket (reason `other`), whatever the model wrote. And a
  conversation verifies **one** tenant: `verify_tenant` for a second id is `other_tenant` (the same id again is
  allowed), and a booking for that second tenant is then denied too. Every tool that takes a `tenant_id`
  (`verify_tenant`, `find_open_repairs_for_tenant`) is checked like `book_contractor`: a tenant id that does not
  normalise, or is `None`, is `malformed_input`; `find_open_repairs_for_tenant` for a tenant other than the verified
  one is `permission`.
- Until a tenant is verified, `get_repair_by_reference` is denied as `not_verified` for **every** reference, real
  or invented: the same answer, so nobody can enumerate which references exist. (A verified tenant can still tell
  "not yours" from "does not exist" by the category; making both answers identical is a design choice for your ADR.)
- An `estimate_gbp` must be above zero (a `0` estimate would walk through any limit) and the gate never raises on an
  enormous one (`10**400` is over the limit).
- When the turn ends while a tool's last result was a `transient` error, the outcome is
  **`escalated/tool_unavailable`**: one desk ticket (the model's, or one the application creates, with reason
  `tool_unavailable`), and if the
  application had to create it, the reply is `UNAVAILABLE_REPLY`, never the model's text. If the model already
  escalated with `tool_unavailable`, there is no second ticket and its own reply stays. A later error of another
  kind on the same tool (a malformed reference, which fails without the database) does not clear the failure: only
  a success does: if the database comes back and the next call succeeds, the failure is cleared, the outcome is
  `replied` and there is no ticket.

### Step 4 — Each agent gets its role's tools; the token stays out of Git

`ROLE_TOOLS` maps `intake`, `scheduling` and `reporting` to their tools, and `tools_for(role)` returns their
definitions in that order. The assistant sends `tools_for(Config().role)`, and the gate reads the same list, so a
scheduling tool called by the intake agent is `unknown_tool`. `find_open_repairs_for_tenant` joins
`book_contractor` behind the verification gate.

In `mcp/.mcp.json`, replace the token with `Bearer ${KESTREL_MAINTENANCE_TOKEN}` (the tests read
`mcpServers.kestrel-maintenance`: keep its `type` `http` and the `Authorization` header holding exactly that
string): the Claude Code docs (read on
17 December 2026) say it expands `${VAR}` and `${VAR:-default}` in `command`, `args`, `env`, `url` and `headers`, and
that an unset variable with no default is used as the literal text, with a warning in `claude mcp list`. **Not
verified live in this lab.** Removing the token from the file is not enough: it stays in Git history and in every
clone, so the token must be **rotated** (replaced at the maintenance system by whoever owns it, here Ravi), and
each developer sets the new value in their own environment. Write it in the ADR. Then write `scan_for_secrets(text) ->
list[str]`, one finding per secret, never repeating the secret, `[]` when the text is safe. It must catch a literal
`Bearer`/`Basic`/`Token` credential in any case or header name, a literal value under a key that says token,
secret, password, api key or authorization (at any depth: in a list, an object, a number), the maintenance
token's own shape (`kmt_live_...`) in **any** field, `args` such as `["--token", "..."]` or `--api-key=...`, a query
string (`?access_token=...`), a 32-character encoded run (40 when it has no digit), the same token split across
`"..." + "..."`, JSON-escaped (`\u0042earer`), fullwidth, with a zero-width character inside a word, hidden in a
`${VAR:-default}`, or in a URL (`scheme://user:pass@host`). `$VAR` without braces is a finding too (the docs
describe only `${VAR}`; we assume it is not expanded, not verified). Anything that is not a string is a finding:
fail closed. A finding gives the rule, the key and a length, **never any character of the secret**, and the scan is
linear in the size of the text (a 100,000-character line must not hang it). UUIDs, `$schema` and the word
"token" in prose are not findings.

The tests also check, in the scan's contract: it reads plain `KEY=value` lines as well as JSON; key names also
include `pwd`, `auth` and a query parameter `key=`; the token prefix `kmt_live` counts in any case and as a key;
`Bearer%20...` (URL-encoded space) counts as `Bearer`; a user-info part (`user:pass@` or a bare token before `@`)
counts on any scheme (`ftp`, `postgres`, not only `https`); a "blob" is letters, digits, `_` and `-` (32 characters
with a digit, 40 without; 30 letters are fine); `Basic` and `Bearer` credentials count even when the secret has no
known prefix. Not findings: an empty `password`, `${VAR}`, `${VAR:-https://host/...}` with a plain default, and
`page=2&sort=asc`. The input may be `None` or `bytes`: a finding, not a crash.

### Step 5 — Write ADR-002

Fill in `starter/docs/adr/ADR-002-tool-catalogue.md` (one page): forcing vs descriptions vs the prompt line, one
catalogue vs per role, the error design, a custom MCP server for the maintenance system vs the community one, the
repair categories as a tool or as an MCP resource. Use the numbers of your measurement. No key: use the figures of the "What we saw on the live API" note in the Academy module, and say in the ADR that they are recorded, not measured by you. Check it against
[`adr-rubric.md`](adr-rubric.md), then compare with `solution/docs/adr/`.

## Which surface, and why

The same need, "each agent sees only its tools, and a failure says what to do", on each surface (docs read on
17 December 2026):

- **Messages API, your own loop** (this lab). You send `tools` on every request, so per-role scoping is the list
  you pass, and errors are `tool_result` blocks with `is_error: true`. `strict: true` guarantees schema-valid
  inputs; `tool_choice` `any`/`tool` returns 400 on Sonnet 5.5, Opus 5.5 and the Fable/Mythos 5.x models (Haiku 5.5 still accepts
  it; `auto` and `none` work everywhere).
- **Claude Agent SDK.** Custom tools are functions in an in-process MCP server (`@tool`, `create_sdk_mcp_server`);
  Claude sees them as `mcp__<server>__<tool>`, and `allowed_tools` pre-approves them. A handler returns
  `"is_error": True` with the message you compose; an uncaught exception reaches Claude as the raw message. Tool
  search is on by default for SDK MCP tools. Not run live in this lab.
- **Claude Managed Agents.** An agent declares `mcp_servers` (`type: "url"`, a name and a URL, no credentials) and a matching `mcp_toolset`,
  where `default_config: {"enabled": false}` plus `configs` enables only the tools listed; credentials come from a
  vault at session creation, "keeping secrets out of reusable agent definitions". The MCP toolset defaults to
  `always_ask`. Not run live in this lab.
- **Claude Code.** Project scope is `.mcp.json` at the repository root, shared through Git; local and user scopes
  live in `~/.claude.json`. Claude Code asks for approval before using a project server in an interactive session
  (not in `claude -p`). The `${VAR}` expansion of this lab's `.mcp.json` was **not verified live**; lab 6 runs
  Claude Code.

This lab's decision: per-role tool lists in the application on the Messages API, structured errors from the
tools, and a team `.mcp.json` that names its token.

## Check

```bash
uv run pytest labs/lab-02-tool-catalogue/starter                 # all pass (226)
uv run pytest -m live -s labs/lab-02-tool-catalogue/starter      # live: needs ANTHROPIC_API_KEY, under 1 cent
cd labs/lab-02-tool-catalogue/starter
uv run python -m kestrel.tool_choice --grid --all                # live: needs ANTHROPIC_API_KEY, about 5 cents
uv run python -m kestrel R-2101 --outage                         # live: needs ANTHROPIC_API_KEY, about 3 cents
uv run python -m kestrel R-2101 R-2102 R-2103                    # live: needs ANTHROPIC_API_KEY, about 7 cents
```

The `cd` line leaves you in `starter/`: the commands after it run from there.

```powershell
uv run pytest labs/lab-02-tool-catalogue/starter
uv run pytest -m live -s labs/lab-02-tool-catalogue/starter       # live, under 1 cent
cd labs\lab-02-tool-catalogue\starter; uv run python -m kestrel.tool_choice --grid --all   # live, about 5 cents
uv run python -m kestrel R-2101 --outage                          # live, about 3 cents
uv run python -m kestrel R-2101 R-2102 R-2103                     # live, about 7 cents
```

The live test prints, for the "before" (Ravi's catalogue and prompt) and "after" variants, how many of the 8
ambiguous requests got the expected tool, and the cost. Then compare with `solution/`: `kestrel/catalogue.py`,
`kestrel/tool_errors.py` and `kestrel/secret_scan.py` open with a table of every case. Write yours before you
read them.

## Going further

- Run `--grid --all` twice. Which picks change between runs? A measurement you rely on needs to say how stable it is.
- `get_repair_by_reference` checks ownership after the call. Move the check into the gate: what does the gate need
  to know that it does not know today?
- Expose the repair categories as an MCP resource in a small server (the `mcp` Python package) and read it once
  at start-up, instead of a tool the model calls (`pip install mcp`, or `uv add mcp`: it is not in this lab's pins).
- **On your own project:** list every tool your agents can call. Which ones accept a free-form URL, query or path,
  and which agents really need them?

## What the exam asks about this

Tool descriptions as the main input to selection (what it does, returns, when to use it and the alternative);
renaming and splitting overlapping or generic tools; an "always use X" prompt line that overrides good
descriptions; structured errors (`isError` in MCP, `is_error` in the API) with a category, a retryable flag and
the next step; an empty result that is not an error; 4-5 tools per agent plus a scoped cross-role tool; `.mcp.json`
with `${VAR}` for a team, user scope for personal servers; community servers for standard integrations, custom
ones for team workflows; MCP resources for catalogues. The revision sheet of **D2** in the training by domain
covers the facts.

Docs: [Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools) ·
[Strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use) ·
[Structured outputs: JSON Schema limitations](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) ·
[Claude Code MCP](https://code.claude.com/docs/en/mcp) ·
[Agent SDK custom tools](https://code.claude.com/docs/en/agent-sdk/custom-tools) ·
[Managed Agents MCP connector](https://platform.claude.com/docs/en/managed-agents/mcp-connector)
