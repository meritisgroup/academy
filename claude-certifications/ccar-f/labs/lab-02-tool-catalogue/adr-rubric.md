# ADR-002 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has numbers: Owen's three repairs and the 20-minute outage, the 14 tools every agent had, the 9 wrong picks in 40, and your own tool-choice measurement (which model, how many right). | |
| 2 | The cause of the wrong picks is stated from a measurement, not assumed: what changed the accuracy (the prompt line, the descriptions, the catalogue) and by how much. | |
| 3 | Forcing the tool is considered and its failure is named (a 400 on Sonnet 5.5 and Opus 5.5; an agent that can never answer on models that accept it). | |
| 4 | Per-role scoping is decided with the list of tools per role, the limit (5 plus one cross-role tool) and why the cross-role tool is justified. | |
| 5 | The error design says the four categories, which one is retryable, and that an empty result and a failed lookup are different answers. | |
| 6 | The MCP choice compares a custom server with an existing one, and says where the token lives (an environment variable referenced as `${VAR}`) and what happens to the token already committed. | |
| 7 | The decision can be checked in the code: a reader knows to open `kestrel/catalogue.py`, `kestrel/tool_errors.py` and `mcp/.mcp.json`. | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date. | |

## A good paragraph

This is what criterion 2 looks like when it is met:

> **Why the intake agent picked the wrong tool.** Ravi's log shows 9 wrong picks in 40 requests. On the same 40
> requests, Haiku 5.5 picks right 39 times with the old catalogue and a neutral prompt, and 16 times once the
> prompt says "always look them up first with search_repairs"; our new descriptions fall to 16 as well under the
> same line. The model was following an instruction. We remove the line and keep the new descriptions, and we do
> not force the tool: forcing is a 400 on Sonnet 5.5, and the measurement says it would fix nothing.

What makes it good: it separates the three suspects (model, descriptions, prompt) with one measurement each, it
gives the numbers a reader can rerun, and it ends on the decision the numbers support.
