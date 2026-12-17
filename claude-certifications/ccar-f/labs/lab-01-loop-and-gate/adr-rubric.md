# ADR-001 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has numbers from the incident and from your live run: at least the £1,500 limit, the £2,400 estimate, the 25 calls, and the cost and calls of one request. | |
| 2 | The rules are written word for word, each one testable: "no `book_contractor` until `verify_tenant` returned verified for the same tenant id", "no booking with an estimate above £1,500". | |
| 3 | At least three places for the rules are compared (system prompt, application gate, Agent SDK `PreToolUse` hook, Claude Code hook), and for each the ADR says how it fails, not only what it does. | |
| 4 | At least two surfaces for the loop are compared (Messages API, Agent SDK, Managed Agents), and the choice is tied to Kestrel's situation (1,100 requests a month, custom tools on Kestrel's own backend), not to a general preference. | |
| 5 | The decision fits in two sentences and can be checked in the code: a reader knows which file and which function to open. | |
| 6 | The prompt is not dropped: the ADR says what the prompt is still for (fewer denied calls, better replies) and that it guarantees nothing. | |
| 7 | The consequences include at least one cost or risk you accept (for example: the gate must follow every new tool; the estimate is the model's own figure). | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date (for example: denials per 100 requests, `turn_limit` escalations, desk tickets reopened). | |

## A good paragraph

This is what criterion 3 looks like when it is met (one option out of four):

> **A rule in the system prompt.** "Always verify the tenant before booking" was in the prompt on 27 December and
> R-2002 was booked anyway: the prompt makes a booking without verification less likely, it does not make it
> impossible, and nothing records when it fails. It costs nothing and helps the model choose well, so it stays,
> but as guidance. A rule Kestrel would have to defend to a tenant whose door was opened by a stranger needs a
> place where it holds every time.

What makes it good: it names the failure with the incident's own request id, it says what the option is still
worth, and it ends on the property the decision is judged on ("every time"), not on a preference.
