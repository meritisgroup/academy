# ADR-004 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has numbers: what Gwen was told with the spike, with the whole transcript and with your design, on which models and in how many runs; Darius and Sunita; 96 % overall, gas 17 of 24. | |
| 2 | It says where the two facts actually live (the claims and maintenance systems), and why keeping the whole transcript would not have saved Gwen. | |
| 3 | Every part of the request is listed in order with its measured token count: prompt, facts block, trimmed records, compaction block, last messages. | |
| 4 | The compaction choice is justified against the alternatives (a summary asked for, threshold compaction and its 50,000-token minimum, context editing), and the ADR says what the summary is allowed to lose. | |
| 5 | Escalation criteria are explicit and testable, a request for a person is honoured without asking anything first, and the ADR says why anger is not a criterion. | |
| 6 | The handoff is described field by field, and says what the desk no longer has to ask the tenant. | |
| 7 | Review is reduced per segment, with a minimum sample, a threshold and a sample kept in auto-approved segments; the ADR names the segments that stay reviewed today. | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date. | |

## A good paragraph

This is what criterion 2 looks like when it is met:

> **Where the facts live.** The £240.00 was agreed by Tomás on the phone and recorded in the claims system; the
> move to Friday 15 January was made by Mossgate in the maintenance system. Neither appears in the 40 turns. Sent
> the whole transcript, Haiku 5.5 and Sonnet 5.5 both said Thursday 14 and did not know the amount; after Ravi's
> summary, both said £280, the claim. A better summary would not fix this: the facts come from the systems of
> record, into every request, outside the history.

What makes it good: it locates each fact in a system, measures the option everyone reaches for first, and
concludes on the source, not on the summary's quality.
