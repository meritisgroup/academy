# Lab 2 — Grounding and change: cite it or don't send it, and never ship a prompt to everyone at once

**Exam domain:** D2 Production Integration, Reliability, and Knowledge Grounding (20 %) —
*Retrieval and Knowledge Grounding at Scale* and *Production MCP and Change Management*.
**Time:** about 2 h 30. **API cost:** under $0.10 (the self-check tests are offline).

**Live tests:** `-m live` on this starter also runs one live test from each of lab 1, at the cost its
README gives; add `-k lab02` to run this lab's alone.

## The situation

On Friday 11 December at 16:40, a prompt change went to **100 % of traffic**: "be reassuring;
when a shipment is late, offer a goodwill gesture". Nobody could switch it off: the prompt was a
string in `agent.py`, so rolling back meant a new build and a redeploy. That took **65 minutes**,
during which the agent sent 214 replies: 31 mentioned a credit, 9 gave a date earlier than the
shipment record.

One of them went to Lena Ortiz at Brightwater Foods (ticket `T-1005` is her answer). She was told
that SHP-55012 would arrive "by tomorrow" and that a credit would appear on her next invoice.
The shipment record says **19 December**, held at Rotterdam customs. The knowledge base says
business plans **have no late delivery credit**, that customs holds are excluded anyway, and
that support never promises a credit. Neither claim came from anywhere.

The prompt change made it worse, but the agent was already exposed:

- `search_kb` ranks whole articles by shared words. On 18 labelled queries it finds **78 %** of
  the relevant articles in its top two results, and less than half of what it returns is relevant.
- The search results reach Claude as a JSON string: nothing in a reply can be traced to a source.
- Nothing stops a reply that states a date or a credit out of thin air.

Your job: make every commitment in a reply traceable to a source, hold back the replies that are
not, and make the next prompt change reach 10 % of accounts first, with a switch that rolls it
back in seconds.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv run pytest labs/lab-02-grounding/starter          # 19 passed, 29 failed: your to-do list
```

`starter/` is lab 1's solution, plus what this lab needs: `fernbrook/retrieval.py` (the old
search, moved), `fernbrook/grounding.py` and `fernbrook/rollout.py` (stubs),
`fernbrook/prompts/v1.md` (today's prompt) and a placeholder `v2.md`, and `tests/test_lab02.py`.
The shared data lives in `ccdv-p/data/`, not in `starter/`: the knowledge base is
`data/kb/*.md` (this lab adds four articles: `cold-chain`, `customs-holds`, `service-credits`,
`tracking-statuses`) and the 18 labelled queries are `data/kb-queries.json`. Lab 1's tests
still run: since this lab, their fake replies that state a date cite a source.

## Steps

Work in `starter/`. Run the tests after each step. The prompts are in
`starter/fernbrook/prompts/`.

### Step 1 — Measure retrieval, then make it clear the bar

Before you change the search, write `retrieval.evaluate`: mean **precision@k** (the share of the k
hits whose article is relevant) and **recall@k** (the share of relevant articles found in the top
k). `python -m fernbrook.retrieval` then prints the baseline: 0.47 and 0.78 at k = 2. (Until
`evaluate` is written, the starter prints `precision@2 = 0.00   recall@2 = 0.00`: that is the
stub, not your search.)

Then replace the search:

- **Chunk by heading**: one chunk per `##` section, each paragraph or bullet a passage of its
  own. The text before the first `##` (under the `#` title) is a chunk of its own, with the
  heading `""`. Keep the article title with every chunk, or "Who does what" no longer matches "customs".
- **BM25**, written by hand (about 30 lines, no new dependency): inverse document frequency, so
  "EORI" outweighs "the"; term-frequency saturation (`k1`); length normalisation (`b`), so a long
  section does not win by size. A crude suffix stripper helps ("delayed" / "delay").

The bar is precision@2 ≥ 0.55 and recall@2 ≥ 0.85. The trap: tuning the tokenizer until these 18
queries pass. A labelled set is a regression test, not a training set; when a real query fails,
add it to the file. Note also that precision@2 has a ceiling below 1: a query with one relevant,
one-section article can only score 0.5.

The tests also check:

- `evaluate(search, queries, k)` takes a function from a query to a ranked list of article names, and queries
  as `{"query": ..., "relevant": [...]}`; it returns `(precision, recall)`, averaged over the queries. Only the
  first k names count.
- `chunk_article(name, text)` returns chunks with `.article`, `.title` (the `#` title, `Customs holds`),
  `.heading` and `.passages`. For `customs-holds` the headings are, in order, `""`, `Documents customs may ask
  for` and `Who does what`, and the second chunk (`Documents customs may ask for`) has 3 passages, one per
  bullet.
- `search(query, k)` returns the k best chunks, best first, each with `.article`; the retrieval bar below is
  measured on it.

### Step 2 — Give Claude sources it can cite

A tool result can carry `search_result` blocks instead of a string. With
`"citations": {"enabled": True}` on each block, Claude cites what it uses: its reply comes back
split into text blocks, and the cited ones carry `search_result_location` citations with the
`source`, the `cited_text` and the passage indexes.

- `search_kb` returns one `search_result` per chunk: `source` like `kb/customs-holds#who-does-what`,
  one text block per passage. The text block is the smallest unit a citation points at.
- `lookup_customer` too: the ETA is in the account record, not in the knowledge base. If the
  record is not citable, a correct date can never be cited.
- The agent records the cited sources on `Result.citations`.

The trap: sending citations back as user input. The SDK sends API version `2026-10-21`, which
rejects a `text` block with non-empty `citations` in a `user` message with a `400` ("text blocks
in `user` messages can't have `citations`"), including inside a `search_result`. Claude's own cited
reply, sent back unchanged in the `assistant` turn, is accepted. The offline tests cannot check
this trap (the fake API does not validate requests): it only shows on the live API, so run the
live check below once step 2 is done.

Three pieces of wiring the tests exercise but this README does not repeat: the agent must pass the
`search_result` blocks through as the tool result, read `block.citations` of every text block of
the final response into `Result.citations` (the `source` strings), and ask
`is_grounded(reply, citations)` before sending (step 3).

The shapes the tests assert. `run_tool` returns `(content, is_error)`; for `search_kb` and `lookup_customer`
`content` is a list of blocks `{"type": "search_result", "source": ..., "citations": {"enabled": True},
"content": [{"type": "text", "text": ...}, ...]}`. A knowledge-base `source` starts with `kb/`; the account
record's `source` is exactly `account/<account id>` (`account/ACC-1001`) and one of its text blocks holds the ETA
(`2026-12-19`). `Result.citations` is a list of those `source` strings, and the agent sends the list of blocks
as the `content` of the `tool_result` (a list, not a string). A `search_kb` call for `customs paperwork`
must return a block whose `source` starts with `kb/customs-holds`.

### Step 3 — Never send a promise that cites nothing

Write the gate in `grounding.py` and call it before the reply goes out:

- A reply **makes a claim** when it contains a number, a day or month name, "tomorrow", or the
  words credit, refund, discount, compensation. A marker is a whole number ("150" is one marker,
  not three). Strip identifiers first: `SHP-55012` states nothing.
- A reply that makes a claim and has **no citation at all** is not sent: `escalated / ungrounded`,
  and the draft stays on the `Result` for the human who takes the ticket.

`claims(reply)` returns the markers as written, in order of appearance: for "It costs 150 EUR, due on 19
December 2026. Ref SHP-55012." it returns `["150", "19", "December", "2026"]` (not `EUR`, nothing from the
identifier). The tests hold back "arrives by tomorrow", "We will credit 15 % ...", "arrives on 19 December" and
"within 5 business days" when nothing is cited, and let through a reply with no marker even though it quotes
`SHP-55012`. A held reply sends nothing to the customer.

Know its limits. It does not check that the citation supports the claim, and one citation lets
every other sentence through. Spelled-out numbers ("in two days", "next week") are not detected:
they slip through the gate. A stricter rule, "every text block with a claim carries a
citation", sounds better and fails on good replies: on the live API, Claude Haiku 5.5 wrote
"Its estimated arrival is 19 December 2026, and" uncited, followed by the cited sentence about the
customs hold. The coarse rule catches what Friday produced: replies that ground nothing.

### Step 4 — Version the prompt and roll it out progressively

- Move the prompt to `prompts/v1.md` (stable) and write `prompts/v2.md` (candidate): every date,
  amount, credit or policy comes from a source and is cited; when the sources do not answer, say
  so and say a colleague will follow up, instead of guessing.
- `PromptRouter.version_for(account_id)`: hash the account, take a bucket from 0 to 99, serve
  the candidate below `rollout_percent`. **Per account**, so a customer sees one behaviour and
  cohorts can be compared. With **sha256**: Python's `hash()` is salted per process, so two
  workers would disagree. Salt it with the candidate's name, so widening 10 % to 50 % only adds
  accounts.
- The kill switch: a JSON file (`Config.rollout_file`, `FERNBROOK_ROLLOUT_FILE`) read for every
  ticket. Flipping `kill_switch` takes effect on the next ticket, with no restart. A file that
  cannot be read means stable, and so does one that parses but has the wrong shape: `null`, `5`,
  `{"rollout_percent": "50"}` or a percentage outside 0 to 100. A switch that crashes the agent
  is no switch.
- Wire it in: `SupportAgent` asks `PromptRouter.version_for` per ticket and sends
  `load_prompt(version)` as the system prompt, instead of the `SYSTEM` constant.
- Record `Result.prompt_version`: lab 3 compares cohorts on it.

The tests also check:

- The versions are named by `Config.prompt_stable` (`v1`) and `Config.prompt_candidate` (`v2`); the request's
  `system` is exactly `load_prompt(version)`. Over 2,000 accounts the candidate share is within 3 points of 0,
  10, 50 and 100 %, and a run in another process (another `PYTHONHASHSEED`) gives the same versions.
- When `rollout_file` is set, its `rollout_percent` replaces `Config.rollout_percent`; when it is `None`,
  the config alone decides.
- Wrong shapes that mean stable, beyond the examples above: a JSON list, a string, a `rollout_percent` of
  `50.5`, `true` or `null`, and a `kill_switch` that is not a boolean (`"no"`, `null`). A well-formed file is
  honoured, and a ticket never raises on a bad file.
- `prompts/v2.md` must not contain `TODO`, must differ from `v1.md`, and must contain the text `cite`, in any case (`cites` or `cited` pass; the word
  `citation` alone does not).

### Check

```bash
uv run pytest labs/lab-02-grounding/starter                 # 48 passed
uv run pytest -m live labs/lab-02-grounding/starter         # live: needs ANTHROPIC_API_KEY, about 2 cents
uv run python -m fernbrook.retrieval                        # from starter/: the retrieval numbers (offline)
uv run python -m fernbrook T-1005                           # live: needs ANTHROPIC_API_KEY, about 2 cents; from starter/
```

Then compare with `solution/`. `retrieval.py` and `rollout.py` open with the idea in a table or a
diagram: write yours before you read them.

## Going further

- Run `T-1005` on both prompts with `rollout_percent` 0 and 100. With `prompts/v1.md`, which
  never asks for citations, Claude still cited three sources on the live API: citations come from
  the `search_result` blocks, not from the prompt. What does the prompt change, then?
- Promote automatically: widen the rollout only while the `ungrounded` rate of the v2 cohort stays
  at or below v1's, and flip the kill switch when it does not. Lab 3 builds the measurement.
- Expose `search_kb` and `lookup_customer` from a **remote MCP server** shared by every agent of
  the company. What changes: authentication, a version on the tool schemas, and a rollout for a
  tool change just like for a prompt.
- Add embeddings next to BM25 (hybrid retrieval) and keep the change only if the labelled set says so.

## What the exam asks about this

Measuring retrieval offline with labelled queries before changing it; chunking and its effect on
what can be cited; grounding replies in retrieved sources with citations, and declaring
uncertainty instead of guessing; holding back ungrounded output in code rather than asking the
model to behave; prompts as versioned artifacts; progressive rollout to a deterministic cohort,
with the version recorded on every result; rollback by configuration, not by redeploy.
