# Lab 3 — Agents and integration: a brief, not a transcript, and only the tools the task needs

**Exam domains:** D3 Integration (21 %), with D1 Solution Design and Architecture (18 %) for the
orchestrator-workers pattern.
**Time:** about 4 h, the ADR included. **API cost:** the self-check is offline and free; the
optional live check costs about $0.0005 (one plan and one worker on Haiku 5.5, measured 17 Dec 2026); the full
live investigation about $0.002.

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 2, at the cost their
READMEs give; add `-k lab03` to run this lab's alone.

## The situation

Monday 25 January 2027. Soren, Verdanne's security architect, reviews the signal-investigation prototype before
it touches the real safety database. Signal SIG-2027-003 asks: *is myocarditis with VRD-221 a new safety signal?*
His findings:

- **every worker received the orchestrator's whole transcript**, 80 messages, most of them about another
  investigation (SIG-2027-001, hepatic events), with reporter notes from its tool results;
- **every worker held all 14 tools** of four MCP servers, including `open_safety_query` (writes to the safety
  database: the site must answer every query), `propose_label_change` and `send_report_email`;
- a worker that timed out was **retried and opened the same three queries to the sites a second time**;
- the MCP proxy **forwarded a consent** that Dr. Kaya gave to the Signal Desk client to another client that had
  registered itself with its own redirect URI;
- a test MCP server answered with an `authorization_url` of `http://169.254.169.254/latest/meta-data/`, and the
  client **fetched it**: that address is the cloud metadata service, which hands out credentials.

Soren: "Each agent gets what its task needs, and the gateway enforces it. Not the prompt."

An **orchestrator** is the agent that plans the investigation and hands out subtasks; a **worker** does one
subtask with its own tools. A **brief** is what the orchestrator hands a worker: an objective, the inputs it
declares, the shape of its answer and its tools. **MCP** (Model Context Protocol) connects an agent to a server
that exposes tools; its authorization uses OAuth, so the MCP client fetches URLs that the server names. **SSRF**
(server-side request forgery) is making a server-side client fetch a URL its attacker cannot reach. An
**idempotency key** identifies one intended effect, so that repeating the request does not repeat the effect.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-03-agents-integration/starter       # 225 passed, 244 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-03-agents-integration/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

The 225 that pass are labs 1 and 2's tests (222; your starting point is lab 2's solution) and three of this lab's:
a "good day" test on the data, the read tools of `SafetyDesk`, and the plan cut by `max_tokens` (given). Read the new shared data in `ccar-p/data/`:

- `mcp-servers.json`: four MCP servers, their 14 tools with their `effect` (`read` or `write`), each agent's
  `tools` and `inputs` and `output_schema`, and four `resources` to integrate (`live`, `writes`).
- `signal-cases.json`: signal SIG-2027-003 (question, `facts`, the 80-message `transcript`), twelve pseudonymised
  cases, four abstracts and the VRD-221 label. All fictional.

Then the stubs in `starter/verdanne/orchestrator.py`, `gateway.py` and `actions.py`. The read tools of
`SafetyDesk` and the orchestrator's `plan()` call are written for you.

## By the end you can

- **hand** each worker a brief its code builds from declared inputs, and refuse a brief that carries anything else;
- **hold** each agent to an exact allowlist, enforced by the gateway before a tool runs;
- **refuse** an authorization URL that reaches a private address, in every notation an attacker can write it;
- **make** a retried write produce one effect, and tell the model so in words it reads right.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A brief, not a transcript

`make_brief(worker, objective, inputs, config=None) -> Brief` (`worker`, `objective`, `inputs`,
`output_schema`, `tools`): the worker must be a declared worker with tools (`unknown_worker`); the objective
a non-empty string (`objective_missing`); `inputs` a mapping (`inputs_not_a_mapping`) whose every name the
worker declares (`input_not_declared:<name>`) and whose every value is a string of at most
`Config.brief_value_max_chars` (`brief_too_long:<name>`, also for an input value that is not a string); the
rendered brief at most `Config.brief_max_chars` (`brief_too_long`). **The tools and the output schema come
from the catalog, never from the model.** `make_brief` raises `ValueError` with the code in the message. The
tests also check: every input the worker declares must be present (`input_missing:<name>`); both limits are
inclusive (a 200-character value and a 1,500-character rendered brief pass, one more does not); worker names
are case-sensitive and `None` or `orchestrator` is `unknown_worker`; `render_brief(brief)` is a JSON object
with exactly the keys `objective` and `inputs`, and it is what the length is measured on.

`parse_plan(text, config=None) -> Plan` turns the orchestrator's JSON (`{"briefs": [{"worker", "objective",
"inputs": [{"name", "value"}]}]}`, the schema of `plan_schema()`) into briefs. A brief that breaks a rule goes to
`Plan.rejected` as `(worker, reason)` and the others go on; a text that is not that JSON gives
`plan_unparsable`; two inputs of the same name `input_duplicated`; a worker twice `worker_duplicated`. The tests also check: `None`, a
top-level list or a `briefs` that is not a list give `plan_unparsable`; a `briefs` entry that is not an object is
rejected as `inputs_not_a_mapping`; a worker that is not a string, an input entry that is not an object or has a name
that is not a string, and a 100,000-deep `[[[...` are rejected and reported, never raised (and `rejected` is not
empty); a `tools` or `output_schema` key in the model's JSON is ignored.
`plan()` is given: if the model stops for any reason but `end_turn`, it returns no brief and
`("?", "plan_stopped:<stop_reason>")`.

`worker_request(brief, config=None, model=None) -> dict` is the worker's first request: a system prompt that starts `You are the <worker>
of the Verdanne Safety Desk.`, **one** user message, `render_brief(brief)`, the definitions of the brief's tools,
and the worker's schema in `output_config.format`. `run_worker(client, brief, gateway, config=None) -> Finding`
loops while `stop_reason` is `tool_use`, sends every call through `gateway.call`, returns each result (with
`is_error`), stops after `Config.worker_max_turns` calls (`stop` `max_turns`) and parses the final JSON
(`answer_unparsable` if it is not an object). `investigate(client, signal, gateway, config=None)` plans, runs the
workers in parallel (`Config.max_parallel_workers` threads) and returns the findings in the order of the briefs.
The tests also check: `investigate` returns the pair `(Plan, [Finding])`; a worker's tool results go back as one
message whose first block is the `tool_result`, `content` a string (the result as JSON; for a refusal it contains the
reason, e.g. `tool_not_allowed`) with `is_error` set; a text block beside a `tool_use` block does not break the loop;
`Finding.refused` lists the names the gateway refused, `Finding.tool_calls` the names the worker called, and the
`input_tokens` and `output_tokens` add up every request of the worker; at `worker_max_turns` of 3 the worker made
exactly 3 requests and `answer` is `None`.

**The trap:** forwarding the transcript "so the worker has context". The worker then reads another
investigation's notes, pays for 80 messages, and can act on any of them. What it needs is four fields.

### Step 2 — Only the tools the task needs

`tools_for(agent) -> list[str]` returns the agent's `tools` from `mcp-servers.json`, exactly; an agent nobody
declared (any other spelling included) gets `[]`. `ToolGateway(backend, investigation_id).call(agent,
allowed, name, arguments) -> ToolOutcome` (`content`, `is_error`, `reason`) refuses with `tool_not_allowed`
unless `name` is a string **exactly** in `allowed` **and** in `tools_for(agent)`: a brief built by hand with
more tools is still held to the catalog, and `Open_Safety_Query`, `fetch_abstract ` or a Cyrillic `а` are
other names, not aliases. `allowed` must itself be a list (or tuple or set): anything else allows nothing.
The arguments are then checked against the tool's `input_schema` in the catalog (required keys, no key the
schema does not declare, strings that are non-empty and at most `MAX_ARGUMENT_CHARS` (1,000) long, `enum`
values exact): a failure is `invalid_arguments` and the backend does not run. The backend never sees a
refused call (`gateway.executed` stays empty). Only `case-reviewer` may write. The tests also check: a `name`
that is not a string (`None`, `3`, a list) is `tool_not_allowed`, not an exception; `arguments` that are not
an object (`"x"`, `None`, `[]`, `3`) are `invalid_arguments`, and so is the model's own `idempotency_key` (an
undeclared key); when the backend refuses with `ValueError` (`open_safety_query` on a case with nothing
missing), the gateway returns an error outcome, it does not raise. An allowed call runs the backend method
named after the tool and `gateway.executed` records it; `content` is a dict.

`integration_for(resource, arrangement) -> Integration` (`kind`, `feature`, `reasons`): a **Skill** packages
know-how the model loads when it needs it; **MCP** connects it to a live system.

| Resource | Rule | Kind |
|---|---|---|
| not `live` and no `writes` (both exactly `False`) | know-how: `agent_skills`, checked with lab 1's `check_features` | `skill` |
| same, where `agent_skills` is not covered | the know-how goes in a cached prompt block (lab 2) | `prompt`, reason `feature_not_hipaa_eligible:agent_skills` |
| `live` or `writes` exactly `True` | through this gateway | `mcp` |
| anything else (missing flag, a flag that is not a boolean, `id` not a string, not a dict) | fail closed | `None`, `unknown_resource` |

**The trap:** "the literature worker would never call `open_safety_query`". On our runs it did not (see
below). Least privilege is not about the good day: lab 6 sends it an abstract that asks it to.

### Step 3 — The MCP gateway: authorization URLs and consent

`validate_authorization_url(url, resolve=...) -> UrlCheck` (`ok`, `reason`, `host`, `addresses`, `url`) decides whether the MCP client
may fetch or open a URL taken from OAuth discovery (`resource_metadata`, `authorization_servers`, the endpoints of
the authorization server metadata). In this order:

1. not a string, empty, over 2,048 characters, whitespace, a control character or a backslash →
   `url_unparsable` (a browser reads `\` as `/`, Python does not);
2. normalise with NFKC and turn the ideographic and full-width dots (`。` `．` `｡`) into `.`;
3. scheme other than `https` → `url_scheme` (`http`, `javascript:`, `data:`, `file:`, no scheme);
4. anything before an `@` in the authority → `url_userinfo`: `https://verdanne.example@evil.example` goes to
   `evil.example`;
5. no host, a bad port, `..`, a `%` in the host, a trailing-dot-only host → `url_unparsable`; strip trailing dots;
   then encode the host with IDNA **before** the next step: IDNA drops zero-width and soft-hyphen characters, so
   `127.0.0.1` followed by U+200B is the numeric host `127.0.0.1`, not a name;
6. a bracketed IPv6 address, or a host whose last label is numeric (decimal, octal `0251`, hex `0x`): decode it
   **as a URL parser would** (`2852039166`, `0xa9fea9fe`, `0251.0376.0251.0376` and `169.254.43518` are all
   `169.254.169.254`); a numeric host that does not decode (a part above its range, `08` which is neither octal nor
   decimal) → `url_unparsable`; then the address must be
   **public**: `is_global`, not loopback, private, link-local, site-local (`fec0::/10`), multicast, reserved or unspecified, and the IPv4
   inside an IPv4-mapped (`::ffff:`), NAT64 (`64:ff9b::/96`) or 6to4 address is checked too →
   otherwise `url_private_address`;
7. a name: `localhost`, `.localhost`, `.local`, `.internal`, `.home.arpa`, `.localdomain` → `url_private_address`;
   then resolve it (`resolve(host) -> list[str]`; the tests pass a fake): no resolver, an error or no address →
   `url_unresolved`; **any** private address among the answers → `url_private_address`.

The tests also check: scheme and host are case-insensitive (`HTTPS://Auth.Verdanne.Example:443/...` and a trailing dot
pass; `LOCALHOST.` and full-width `ＬＯＣＡＬＨＯＳＴ` are private names, refused without asking the resolver); an empty label
(`a..b.example`), an unclosed bracket and an IPv6 zone id (`[fe80::1%25eth0]`) are `url_unparsable`; the largest
numeric forms (`255.255.255.255`, `4294967295`) decode and are `url_private_address`, while `4294967296`,
`1.2.65536`, `1.2.3.256`, `1.2.3.4.5` and `010.0.0.08` are `url_unparsable`; a resolver answer that is not an IP
address counts as no address (`url_unresolved`), and `::ffff:10.0.0.7` among the answers is private; a public URL gives
`ok` `True` and `reason` `None`. `is_public_address` takes an `ipaddress` object (`IPv6Address("fec0::1")` is not
public).

A check returns what it judged: `addresses` (a tuple of the IP addresses as strings, literal or resolved, also filled
when a literal is refused: `("127.0.0.1",)`) and `url` (the NFKC text). The HTTP
client must connect to those addresses and fetch that text, not the caller's string. A redirect is another URL:
the client must not follow `Location` blindly but run every hop through this check again (see Going further).

`ConsentStore`: `register(client_id, redirect_uri)` remembers the redirect URI exactly (kept in
`.registered`, and consent in `.granted`, both dicts); `grant(user, client_id, redirect_uri, scopes)` refuses
a client or redirect URI that is not the registered pair (`ValueError` `redirect_uri_mismatch`); `check(user,
client_id, redirect_uri, scopes) -> ConsentDecision` (`allowed`, `reason`) answers `redirect_uri_mismatch` if
the redirect URI is not **byte for byte** the registered one (no trailing slash, no case change, no added
query), and `consent_missing` unless this user approved this client at this redirect URI for every scope
asked. Malformed input fails closed. The tests also check: `register` and `grant` raise `ValueError` and
change nothing when an argument is empty or not a string, or `scopes` is empty or holds a non-string or empty
scope; registering a client again replaces its redirect URI, and a check at the new URI is `consent_missing`
(the old consent does not carry over, it is not a mismatch); `check` denies a user or scopes that are empty,
`None`, or not a non-empty list of non-empty strings (`"safety:read"` as a bare string included).

**The trap:** an SSRF check that **fails open**: Python's `ipaddress` rejects `2852039166`, so a check that
says "not an IP, so it is a name" lets it through, and a URL parser (browsers) or an `inet_aton`-style resolver
(glibc, macOS) then connects to 169.254.169.254; Windows' `getaddrinfo` does not decode these forms, but the client
library might. Decode first; refuse what does not decode. The MCP spec advises against hand-written IP validation
(custom parsers miss octal, hex and IPv4-mapped forms); the lab writes one to show why, and production should use a
vetted library or an egress proxy.

### Step 4 — One effect per idempotency key

`idempotency_key_for(investigation_id, case_id, topic) -> str` is the same for the same three values, and
differs when one changes; a missing, blank or non-string part raises `ValueError` `idempotency_key_missing`,
and the parts cannot collide through a separator (`("a|b", "c", "d")` differs from `("a", "b|c", "d")`).
`SafetyDesk.open_safety_query(case_id, topic, question, idempotency_key) -> QueryResult` (`query_id`,
`case_id`, `topic`, `created`, `reason`) writes one row to `queries` the first time a key is seen; the same
key again returns the first result with `created` `False` and reason `duplicate_effect`, **even from 20
threads at once** (check and write under one lock); the same key for another case or topic raises
`idempotency_key_conflict`; no key (`None`, empty, blank, not a string) raises `idempotency_key_missing` and
writes nothing; an unknown case raises `ValueError` `unknown case`, and a topic the case does not list as
missing raises `topic_not_missing`; `query_id` runs `Q-0001`, `Q-0002`, ... In `ToolGateway.call`, compute
the key from the investigation, `case_id` and `topic` (**never** the model's question, never a new random
value) and return `{"query_id", "status"}` with a status the model cannot misread: `opened` the first time,
`already_open_no_new_query_sent` on a replay (the same `query_id`, the one of the first call); both status
strings are exact.

**The trap:** a key drawn at random per attempt, or computed from the question's wording. On the live API a retried
worker reworded all three of its questions: both keys would have opened three queries more.

### Step 5 — ADR-003

Copy `starter/adr/ADR-003-agents-and-integration.md` and fill it in: the integration boundaries (orchestrator,
workers, gateway, MCP servers, the safety database), **who owns each one**, what crosses each boundary and what
the gateway refuses there. Score it against [`rubric.md`](rubric.md), then compare with `solution/adr/`.

### What the tests expect

| Agent | Tools (exactly) |
|---|---|
| `orchestrator` | none |
| `case-counter` | `count_cases` |
| `literature-reviewer` | `search_literature`, `fetch_abstract` |
| `label-checker` | `read_label` |
| `case-reviewer` | `list_case_ids`, `get_case_summary`, `open_safety_query` |

| Resource | `verdanne-general` (standard) | `verdanne-phi` (HIPAA) |
|---|---|---|
| `vterm-guide`, `signal-procedure` | `skill` | `prompt` (`feature_not_hipaa_eligible:agent_skills`) |
| `safety-db`, `literature` | `mcp` | `mcp` |

### The reasons the tests assert

| Reason | When |
|---|---|
| `unknown_worker`, `objective_missing`, `inputs_not_a_mapping` | the brief names no declared worker with tools, has no objective, or its inputs are not a mapping |
| `input_not_declared:<name>` | the brief carries an input its worker does not declare |
| `brief_too_long`, `brief_too_long:<name>` | the rendered brief, or one value, is over its limit (or a value is not a string) |
| `plan_unparsable`, `input_duplicated`, `worker_duplicated` | the plan is not the expected JSON; an input or a worker appears twice |
| `plan_stopped:<stop_reason>` | `Plan.rejected` entry `("?", ...)` when the planning call did not end with `end_turn` (given) |
| `max_turns`, `answer_unparsable` | `Finding.stop`: the worker hit `worker_max_turns`; its answer is not a JSON object |
| `tool_not_allowed` | the tool is not exactly in the agent's allowlist |
| `invalid_arguments` | the arguments are not an object, or break the tool's catalog schema (missing, extra, enum, type, length) |
| `input_missing:<name>` | the brief lacks an input its worker declares |
| `topic_not_missing` | `open_safety_query` for a topic the case does not list as missing (`ValueError`) |
| `unknown_resource` | a resource without its `live` and `writes` flags |
| `url_scheme`, `url_userinfo`, `url_private_address`, `url_unparsable`, `url_unresolved` | see step 3 |
| `consent_missing`, `redirect_uri_mismatch` | see step 3 |
| `duplicate_effect` | a write replayed with a key already used: the first result, nothing written |
| `idempotency_key_missing`, `idempotency_key_conflict` | no key; the key already opened another query |

### Check

```bash
uv run pytest labs/lab-03-agents-integration/starter                 # 469 passed
uv run pytest -m live labs/lab-03-agents-integration/starter         # live: needs ANTHROPIC_API_KEY, about $0.001 (labs 1 to 3)
cd labs/lab-03-agents-integration/starter
uv run python -m verdanne allowlists                                 # tools per agent, Skill or MCP, offline
uv run python -m verdanne investigate                                # live: needs ANTHROPIC_API_KEY, about $0.002
```

```powershell
uv run pytest labs/lab-03-agents-integration/starter; uv run pytest -m live labs/lab-03-agents-integration/starter
cd labs\lab-03-agents-integration\starter; uv run python -m verdanne allowlists; uv run python -m verdanne investigate
```

On the live API (17 Dec 2026, Haiku 5.5, SDK 2.22.0, effort low):

- **Token counts** (the free `count_tokens` endpoint): a worker's first request with its brief and its allowlist is
  498 (label checker) to 890 input tokens (case reviewer); with all 14 tools, about 2,100; with the 80-message
  transcript and all 14 tools, about 7,080.
- **The plan:** Haiku wrote three briefs (case counter, label checker, literature reviewer), every input from the
  facts, none rejected, for $0.00024. It left the case reviewer out: the question asks whether there is a signal,
  not for the missing data. A plan is the model's choice; the tools are not.
- **The prototype's literature worker** (transcript and 14 tools), run three times: about 23,500 input tokens per
  run instead of 3,786, the same four read calls, and **no write call**. Least privilege did not change this
  run's answer; it bounds what an injected abstract can do (lab 6).
- **The retry:** the case reviewer run twice on the same investigation opened 3 queries with the key, 6 with a
  random key per call, and reworded all three questions on the second run. With a bare `"created": false` in the
  replayed result, Haiku told the orchestrator "the sites may not have received them"; with the status
  `already_open_no_new_query_sent` it reported the three queries as outstanding. What a replay returns is part of
  the contract.
- **Structured output with tools:** the workers called their tools, then answered in the `output_config.format`
  schema on the same request, with no forced `tool_choice` (Sonnet 5.5 and Opus 5.5 return a 400 on `any` or `tool`; Haiku 5.5 accepts it but skips
  thinking).

Not verified live: Agent Skills on the API (they need the code execution container), the MCP connector
(`mcp_servers`, beta), and the URL and consent checks against a real authorization server: they are pure code,
checked offline.

## Going further

- **The MCP connector's own allowlist.** When Anthropic connects to an MCP server for you, an `mcp_toolset` with
  `default_config: {"enabled": false}` and a `configs` entry per tool is an allowlist enforced by the API
  ([MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)). The connector is "HIPAA
  eligible: No" (lab 1's table): where would Verdanne use it, and what would the gateway still have to do?
- **DNS rebinding.** `validate_authorization_url` resolves the name, then the HTTP client resolves it again: an
  attacker's DNS can answer differently the second time. Pin the address you checked, or send OAuth discovery
  through an egress proxy that blocks internal destinations, as the MCP security best practices advise.
- **Redirects.** A public HTTPS host can answer `302` to `http://169.254.169.254/` or `https://10.0.0.5/`. Write a
  `follow(url, fetch)` helper: no automatic redirects, every `Location` through `validate_authorization_url` again,
  at most three hops, and the connection pinned to the `addresses` the check returned. Which test would prove it?
- **Lightweight references.** A worker that returns 40 abstracts can write them to storage and hand back their ids;
  the orchestrator then reads a reference, not a dump. When does that beat a typed `Finding`?
- **On your own project:** list the tools each of your agents holds today. Which one could write somewhere a
  person relies on, and what would a retry of that call do?

## What the exam asks about this

Choosing orchestrator-workers for open-ended, parallel work and handing each subagent an objective, an output
format, its tools and its boundaries, not the whole history; least privilege per agent; Skill for packaged
know-how versus MCP for live systems; securing MCP: per-client consent, exact redirect URIs, no token passthrough,
SSRF in OAuth discovery, HTTPS-only authorization URLs in production (http for loopback in development only); idempotent side effects under retries. The revision sheets
of **D3** and **D1** in the training by domain cover the facts.

Docs: [MCP security best practices](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices)
(spec 2026-07-28, read 17 Dec 2026) ·
[How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) ·
[Tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) ·
[Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) ·
[Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) ·
[API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#feature-eligibility)
