# Lab 3 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your project, your
skill and your test log. 12 or more out of 14, with no 0: you have the skill. Then compare with
[`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **Short instructions, each rule with its reason** | Your project instructions hold 300 words or fewer: role, audience, sources, limits, format. Rules say what to do ("Sign off 'The Plant Doctor team'"), and each rule that could be bent carries its reason ("replies go out from a shared inbox"). Nothing about the rota, CRM tags, holidays or the Monday report. |
| 2 | **Reference in knowledge, and still found** | The handbook is in the project knowledge, not in the instructions, and R5 (Sunday appointment, what to bring) is still answered right from it: no Sunday slot, a sealed bag of leaves. |
| 3 | **One dated version of each rule** | RP-2025 is no longer in knowledge, **and** the handbook's own copy of it (section 7, "14 days", "£10 voucher") is replaced by a pointer to RP-2026, and section 6 (sign-off) by a pointer to the instructions. Two length rules became one, set in the instructions. |
| 4 | **No rule in the description** | The sign-off rule is in the instructions; the description only tells people what the project is for. All five repaired drafts are signed "The Plant Doctor team". |
| 5 | **Model and effort chosen per task, with the reason** | A line each for the routine reply and the hard case (H1), naming the model and the effort level and why, in terms of the help centre: routine work at Low or Medium stretches usage; a request with several interacting questions gets more effort, or a stronger model, after a test. |
| 6 | **A skill description that says when, and when not** | Odile's `SKILL.md` description names what the skill is for (marketing copy for customers), when to use it, and what it is not for (helpdesk replies, internal notes, supplier e-mails). You tried one request where it should load and one where it must not, and wrote down what happened. |
| 7 | **Tested before it is announced** | Your log has R1 to R5 run in new chats, before and after, with the sign-off, the length and the policy checked for each. Kwame's HR project has "Use account memory" off, and you can say where his one-off sensitive question goes (an incognito chat, outside any project). |

Score 1, typically: instructions under 300 words but rules without reasons, or still a list of
"don't"s (1); the handbook moved but cut so hard that R5 now says "our guides don't cover
appointments" (2); RP-2025 removed but the handbook's section 7 left as it was (3); the sign-off
copied into the instructions but also left in the description "to be safe" (4, no harm, but no
point: Claude never reads it); "Opus at Max for everything" or "Haiku for everything" (5); a
description that says when to use the skill but not when not to (6); the repaired project
tested on one request, or told to the team first and tested after (7).

## A worked good output

The repaired instructions are in [`solution/instructions-v2.md`](solution/instructions-v2.md),
the knowledge list and the handbook edits in [`solution/knowledge-list.md`](solution/knowledge-list.md),
the skill in [`solution/SKILL.md`](solution/SKILL.md). Two lines of each, for a quick check:

> **Instructions.** "Sign off 'The Plant Doctor team', never with a personal name: replies go
> out from a shared inbox and any of 14 people may send them."

> **Knowledge.** Four care guides, RP-2026, `plant-doctor-handbook-2027.md` (sections 6 and 7
> now point to the instructions and to RP-2026). RP-2025: removed.

> **Skill description.** "Writes and edits Bramblewick Garden Centres' marketing copy for
> customers in the brand voice … Do not use for Plant Doctor helpdesk replies to customer
> e-mails, internal staff documents, or messages to suppliers; those have their own rules."

**Why it scores 2.** Each rule lives in one layer, the one that reaches exactly the chats that
need it: the sign-off in the project's instructions (every helpdesk chat, nobody else's), the
reference in its knowledge (material to draw on, not rules for every reply), the brand voice in a skill
(loaded for marketing, anywhere, and only then).

**For contrast, a setup that scores 0 on criteria 3 and 4** (the project as found): the
sign-off in the description and "your own first name" in the handbook, two returns policies
and a third copy in the handbook. On the live API, **15 of 15** drafts were signed
"[your first name]", and **6 of 6** returns drafts carried a note to the reviewer about the
handbook and RP-2026 disagreeing.
