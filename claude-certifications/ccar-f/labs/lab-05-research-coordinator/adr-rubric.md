# ADR-005 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has numbers: calls for the Eastmoor count with the spike and with your plan, what happened to the 18 %, what the report said when the inspections timed out, on which models and in how many runs. | |
| 2 | Each source is named with its date and how it was measured (inspected homes vs survey respondents), so a reader sees why 18 % and 31 % can both be right. | |
| 3 | It says who decides which subagents run (code or model), shows one question that needs one subagent, and says what happens to a question no rule matches. | |
| 4 | The brief is described field by field (objective, output format, sources, boundaries, known findings), with the source partition and what a subagent does not see. | |
| 5 | Failure handling is a table or a list by type: which types are retried locally and how many times, what the coordinator receives otherwise, and how a failure reaches the board. | |
| 6 | It says what a finding must carry to enter the report, and what happens to two figures that disagree. | |
| 7 | The surface is decided against at least three alternatives (Agent SDK subagents, Managed Agents, Claude Code, a fixed pipeline), with a fact for each, not an opinion. | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date. | |

## A good paragraph

This is what criterion 2 looks like when it is met:

> **Two figures, both right.** For Millbrook, the 2024 stock condition inspections found damp or mould in 9 of 50
> homes inspected (18 %, June 2024); the 2025 tenant survey found 66 of 212 respondents who had damp or mould in
> the previous 12 months (31 %, June 2025). One counts what an inspector saw in a sample of homes on one day, the
> other what tenants remember over a year. The report gives both, with their source and date, and says so; it
> never averages them, and never keeps the one that was read last.

What makes it good: it names the measure behind each figure, dates both, and says what the report does with them.
