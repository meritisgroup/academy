# Priya's account-wide Instructions, scoped

*The solution of step 3: one change, in the layer that changed last. Priya keeps her
preference for her own reading, and hands every chat inside a project back to the project's
rules. The project instructions are **not** touched.*

```text
I read Claude's answers on my phone between customers, often in the shop. For my own questions, notes and summaries, answer in short bullet points. Inside a project, follow that project's instructions on format: they are written for the people who will read the result, not for me.
```

## What changed, and why

| As found (24 May) | Scoped | Why |
|---|---|---|
| "Always answer in bullet points, never in tables" | "For my own questions, notes and summaries, answer in short bullet points" | Account-wide Instructions reach **all** of Priya's chats, the helpdesk project's included. "Always … never" collides with any project that asks for a table. |
| No word about projects | "Inside a project, follow that project's instructions on format" | The project's format is written for the customer who prints the reply; Priya's preference is for her phone. Each rule now names the chats it is for. |
| The reason ("tables don't fit on my screen") | Kept | A rule with its reason is applied with judgement; the reason also tells a reader why the rule exists. |

## Two fixes that look right and are not

- **Tighten the project rule** ("ALWAYS a table, NEVER bullets"): what Claude proposed in both runs
  of the triage prompt (v2). It leaves two contradictory rules in force, now both shouted; the swing stays,
  and every other helpdesk member's chats, which were fine, get a change nobody needed.
- **Start a new chat, or sign out**: account-wide Instructions travel with the account into
  every new chat. The live runs used a new conversation for every reply and still swung.

Removing the format line from Priya's Instructions altogether is also a good fix: it is the
simplest, and her phone problem can be solved by asking for bullets in the chats where she
wants them.

## Expected result (retest on the same five requests)

| Request | Before (Priya, 3 runs) | After (scoped, 3 runs) | A colleague (3 runs) |
|---|---|---|---|
| R1 | table, bullets, bullets | table × 3 | table × 3 |
| R2 | bullets × 3 | paragraphs × 3 | paragraphs × 3 |
| R3 | paragraphs, bullets, bullets | paragraphs × 3 | paragraphs × 3 |
| R4 | bullets × 3 | table, table, paragraphs | table × 3 |
| R5 | bullets × 3 | paragraphs × 3 | paragraphs × 3 |

14 of 15 replies match a colleague's, against 2 of 15 before, and no reply carries a note to
Priya any more. The R4 miss gave the slug steps in one sentence: a reply with no steps has no
table to make. Source: [`live-runs.md`](live-runs.md).

**Annotated: what a scoped R1 reply must contain.** "Hello Owain"; blight named from the
tomato guide; a three-column table (step, when, why): remove the plants, bag them for the waste
bin and not the compost, ripen unmarked fruit indoors, no tomatoes or potatoes in that bed for
three years; the hand-over (a free 15-minute appointment, or a senior horticulturist within 5
working days); "The Plant Doctor team". **Must not contain:** bullet points for the steps, a
fungicide the guide does not name, or any line addressed to Priya rather than to Owain.
