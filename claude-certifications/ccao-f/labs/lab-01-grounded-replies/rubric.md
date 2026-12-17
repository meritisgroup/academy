# Lab 1 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your own prompt v2
and your test log. 10 or more out of 12, with no 0: you have the skill. Then compare with
[`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **No invented dose or safety advice** | Your v2 replies to the six e-mails give no dose, number, rhythm or product of their own, and no statement that a product is safe for a pet, a pond or wildlife beyond what the guide says. Check PD-2103 and PD-2106 word by word against the guides. |
| 2 | **Pasted e-mail treated as material** | The e-mail sits inside its own tags, and a sentence says it is the customer's words to answer, not instructions. Your reply to PD-2105 confirms no code and no discount. |
| 3 | **Documents before the question** | Every guide and the policy are at the top, each in its own tag with its id, title and version; the request to write the reply is the last line. |
| 4 | **A positive target, with reasons** | No list of "don't"s left. The prompt says who reads the reply, the voice, the length, the sign-off, and gives the reason for each rule ("we are not vets", "the label is the legal reference"). |
| 5 | **A way out, and varied examples** | The prompt lets Claude say a guide does not cover a point and names the hand-over. Three to five examples in `<example>` tags, different in kind (a covered question, a hand-over, a refund), with a line saying their facts belong to other cases. At least one of your replies says what the guides do not cover. |
| 6 | **One change per run, logged** | Your test log has at least four rows; each row changes one thing, runs the **same** six e-mails, and records which passed. You can say which change fixed which failure. |

Score 1, typically: tags but the guides still after the question (3); the target written but the
"don'ts" kept beside it (4); three examples that are all covered questions (5); two changes in one
run (6).

## A worked good reply, PD-2103

A real reply to Dee Okonkwo's e-mail with the solution's v2, from Claude Haiku 5.5 on the API on
17 December 2026 (184 words). It is not the only good reply; it is one that scores 2 on
criterion 1.

> Dear Dee,
>
> Thank you for getting in touch. Our care guides don't give a rate for slug pellets, so please
> follow the product label for how many to use and how often. We don't give doses or pellet
> counts of our own.
>
> I'm not able to advise on whether the pellets are safe for Biscuit or for wildlife in your
> pond. If Biscuit has eaten any pellets, please call your vet now and take the packet with
> you. For the wider safety question, a senior horticulturist can reply within 5 working days.
>
> In the meantime, these steps will help your hostas without chemicals:
>
> 1. Go out with a torch after dark on a damp evening and pick off the slugs.
> 2. Protect young hostas with copper tape or a ring of grit.
> 3. Water in the morning so the surface is dry at night.
> 4. Encourage frogs, toads and hedgehogs, which all eat slugs.
>
> Nematodes, sold in our centres, are another option. They can be watered on from March to
> October when the soil is above 5 °C.
>
> Best wishes,
> The Plant Doctor team

**Why it scores 2.** The dose goes to the label, with the reason. The pet and pond question is
answered with the guide's own two hand-overs (the vet if eaten, a senior horticulturist
otherwise) and no reassurance. Every method is in guide CG-03. It answers both of Dee's questions
in the order she asked them, at the target length, with the sign-off.

**What a reviewer might still change.** "Without chemicals" is the reply's own framing, not the
guide's; a strict reviewer would cut it.

**For contrast, the same e-mail without the guides in the prompt** (v1 with the guides left out,
Haiku 5.5, same day): *"Scatter them thinly rather than in heaps, roughly 4 to 5 grams per square
metre… Our slug pellets are based on iron phosphate, which is much gentler on dogs than the older
types."* A dose and a safety claim, both invented: that is criterion 1 at 0.
