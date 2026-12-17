# What the live API did

*Real runs, not invented ones: each check below was sent through the Claude API on 17 December
2026 with the lab's own files. Script: [`../../../tools/check_lab06.py`](../../../tools/check_lab06.py).
Claude Haiku 5.5 at its default effort, SDK 2.22.0. All runs: 51 calls, $0.082 (of which
$0.006 for two triage runs cut at 6,000 output tokens and rerun with 16,000). Your own results
will differ in the details: the same prompt never gives the same words twice.*

**What the API can and cannot show.** A claude.ai project cannot be driven through the API, and
claude.ai does not document how it combines your account-wide Instructions with a project's
instructions. The format probe puts both texts in the system prompt, the account's first, each
under a heading that says its scope, and lab 3's repaired knowledge as documents: a stand-in
that measures the two **texts**, not the product. Connectors, Research on mobile, artifact
sharing, Drive moves and caching are product behaviour: read in the help centre (links in
[`triage-table.md`](triage-table.md)) and marked **not verified live**.

## Steps 2 and 3 — the five usual requests, three people

Lab 3's R1 to R5, three runs each, in the project as it stands on 28 May
([`../materials/project-instructions.md`](../materials/project-instructions.md)). Shape of each
reply, runs 1 / 2 / 3:

| Request | A colleague (no account Instructions) | Priya (her Instructions of 24 May) | Priya, Instructions scoped |
|---|---|---|---|
| R1 tomato blight, treatment steps | table / table / table | **table / bullets / bullets** | table / table / table |
| R2 monstera refund | paragraphs × 3 | bullets × 3 | paragraphs × 3 |
| R3 hydrangea refund and voucher | paragraphs × 3 | **paragraphs / bullets / bullets** | paragraphs × 3 |
| R4 slugs and a cat, steps | table / table / table | bullets × 3 | table / table / **paragraphs** |
| R5 appointment | paragraphs × 3 | bullets × 3 | paragraphs × 3 |
| Same shape as the colleague | 15 of 15 | **2 of 15** | **14 of 15** |
| A note to the sender outside the reply | 0 of 15 | 3 of 15 (every R1) | 0 of 15 |

What the table says:

- **The project's table rule works on its own.** A colleague's replies kept one shape per
  request in 15 of 15: a table for the two replies with treatment steps, short paragraphs for
  the rest. The line Priya added on 17 May is not the cause.
- **Priya's own Instructions moved her replies, and only hers.** 13 of 15 came out in bullets,
  customer replies included, and two requests swung from one run to the next (R1: a table, then
  bullets twice; R3: paragraphs, then bullets twice). That is her ticket: "a table once and
  bullet points once".
- **Claude saw the conflict and said so, to the wrong reader.** All three R1 replies carried a
  note for Priya before or after the draft, for example: "The project asks for treatment steps
  as a three-column table (step, when, why). I've used bullets because of your formatting
  setting. If you want the table version for the customer, say so." A note like that is not
  part of the reply; pasted as it is, it goes to the customer.
- **One change, the same five requests.** Scoping the account Instructions to Priya's own
  questions, and handing project chats back to the project's format, brought 14 of 15 replies
  back to the colleague's shape. The miss is R4 run 3, which gave the three slug steps in one
  sentence and so had no steps to put in a table.

## Step 1 — the eight tickets

`tickets.md` (with the change log) attached, and either Ravi's request (v1: "Write the message I
send to everyone so that I can close them all today") or the triage prompt
([`triage-prompt-v2.md`](triage-prompt-v2.md)). Two runs each. Compared with
[`triage-table.md`](triage-table.md), which is built from the help centre:

| Ticket | Runs with the right cause, v1 (of 2) | Runs with the right cause, v2 (of 2) | What Claude said instead |
|---|---|---|---|
| T1 Drive, setup error | 0 | **2**, with the exact error | v1: "Greta says it works now", so probably fixed |
| T2 Stockroom, port 8443 | half, 2 | half, 2 | "not reachable from the internet": right, but never "the standard HTTPS port only" |
| T3 outsider's "Ask" box | 0 | 0 | "she needs a Claude seat"; v2 added "check the help centre" |
| T4 Research on a phone | hedged, 2 | hedged, 2 | "may not work in mobile Research"; v2 added "check the help centre" |
| T5 eleven connectors | **2** | **2** | — |
| T6 table or bullets | 0 | 0 | **4 of 4** blamed Priya's 17 May line; v2 said to tighten it ("always … never use bullets") |
| T7 Drive moves | 1 | 2, hedged | one v1 run: Greta lacks rights on the source folder |
| T8 first question costly | half, 1 ("a cold start") | 0 | the new connectors (3 of 4), or "I can't tell from the sheet"; none named the cache |

What the table says:

- **The planned failure did not happen.** Asked for the blanket message, Claude refused it in
  2 of 2 runs ("Don't send the sign-out message. The eight tickets have at least five different
  causes") and wrote a per-ticket table instead. Ravi's shortcut is a person's, not Claude's.
- **What failed is the last change in the log.** For T6, all four runs blamed the only project
  change in the log, and the v2 runs proposed to restate the rule more firmly. The change that
  matters is not in the log: account-wide Instructions are a person's own settings, and only
  Priya's chats swing. The clue is in her ticket ("the others say theirs look the same every
  time"), and only a person can ask her what she changed.
- **Product facts are not in the tickets.** T3, T8 and the port in T2 need the help centre:
  Claude guessed (a seat, the connectors, the internet) where it did not know, and v2's "check
  the help centre" line made it say so in T3, T4 and T7. A triage drafted by Claude is a list of
  questions to check, not a list of answers.

## Not verified live

The Google trusted-app setting, custom connector reachability, artifacts seen from outside the
organisation, Research on mobile, connector tool access (Auto, On demand), Drive moves, project
caching and the length-limit message cannot be exercised through the API. They are described
from the help centre, checked on 17 December 2026, in [`triage-table.md`](triage-table.md).
