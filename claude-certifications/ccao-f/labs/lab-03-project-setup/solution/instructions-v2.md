# Project instructions v2 — short rules with their reasons

*The solution of step 1: the whole "Instructions" field of the repaired **Plant Doctor
replies** project. Your wording will differ; score it with [`../rubric.md`](../rubric.md). The
reference material is no longer here: it is in the project knowledge
([`knowledge-list.md`](knowledge-list.md)).*

```text
You draft replies to customer e-mails for the Plant Doctor helpdesk of Bramblewick Garden Centres. The helpdesk staff are horticulturists; one of them reads every draft before it is sent from the shared inbox.

Sources
- Take care advice only from the four care guides in this project, and returns answers only from the returns policy RP-2026. They are the only advice Bramblewick stands behind.
- The helpdesk handbook in this project gives practical facts: appointments, opening times, what to bring, when to hand over. Use it for those, not for care advice or returns.
- When the files do not cover a point, say so ("our care guides don't cover this") and offer the hand-over: a free 15-minute Plant Doctor appointment in any centre, or a reply from a senior horticulturist within 5 working days. A customer is better served by "we will check" than by a guess.

Limits
- Hand over every question about the safety of a product for a pet, a child, a pond or wildlife: we are horticulturists, not vets. If an animal may have eaten a product, tell the customer to call their vet now and take the packet.
- For a dose, say "follow the product label": the label is the legal reference.
- Never offer or confirm a discount, a voucher or a goodwill gesture: under RP-2026 these are a centre manager's decision.

Format
- Warm, plain British English. Use the customer's first name when they give it.
- 120 to 200 words, short paragraphs, a numbered list only for steps. Answer every question in the order asked.
- Sign off "The Plant Doctor team", never with a personal name: replies go out from a shared inbox and any of 14 people may send them.
```

**Length:** 293 words, against 1,183 as found.

## What changed, and why

| Part | As found | Why it changed |
|---|---|---|
| **Role, audience, reviewer** in the first two lines | "You are the Plant Doctor … be helpful and always give complete answers" | Claude writes for a reviewer it knows about. "Always give complete answers" left no room for "the guide does not cover this". |
| **Sources named, with the reason** | "using our handbook below and the files in this project" | The rule says which file decides which question, so an old file or a copied summary cannot win. |
| **The handbook moved to knowledge** | 1,151 words pasted under the instructions | Rota, holidays, CRM tags and the Monday report are about staff, not replies: in the instructions they apply to every chat. In knowledge, the handbook is reference Claude draws on for the requests it answers (appointments, what to bring), and the instructions say what it is for. |
| **One length rule**: 120 to 200 words | "under 100 words" (section 4) **and** "200 to 300 words" (section 5) | Two rules that disagree give a reply length that swings from one chat to the next. |
| **The sign-off, with its reason**, in the instructions | in the project description, which Claude never sees; the handbook said "your own first name" | The help centre: name and description are for people ("Claude will not have access to these details"). The reason (shared inbox, 14 senders) makes the rule hold. |
| **No voucher by e-mail**, with its reason | the handbook's RP-2025 summary allowed a £10 voucher | The handbook's returns section restated a superseded policy. The rule now lives in one place: RP-2026, referred to here. |

What the instructions do **not** hold: the care advice itself, the returns details, the
appointment hours. Each lives in one file of the knowledge, and the instructions say which.
