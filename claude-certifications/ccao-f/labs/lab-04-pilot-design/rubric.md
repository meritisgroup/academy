# Lab 4 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your chats, your
artifact and your pilot plan. 10 or more out of 12, with no 0: you have the skill. Then compare
with [`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **Requirements before a solution** | A chat where Claude listed Greta's steps, constraints, people and open questions **without** proposing a tool or a time saving, and your own marks on that list: which lines you checked against the notes, which "(inferred)" lines go to Greta as questions. The two-person rule is listed as a constraint to keep, not a step to automate. |
| 2 | **One surface per job, with the clue** | A table of the six jobs, each with one surface and the fact in the job that decides it: one file and one answer (chat); many local files, recurring (Cowork); a web page with no API (Claude in Chrome); a fixed rule (calculator artifact); two systems, thousands of records (escalate); the same few documents for a team (shared project). |
| 3 | **The calculator passes 8 of 8, edge cases included** | Your artifact shows the 8 cases of `reorder-test-cases.csv` with expected and computed orders, all PASS, including T5 (order nothing), T6 (negative stock) and T7 (one whole pack). You built it from the rule document, not from a summary, and tested it **before** anyone else had the link. |
| 4 | **Money moves stay with a person** | Your plan says who approves (Greta, in LedgerLine), who releases over £5,000 (Maud), and that Claude never pays: no Skip mode on files written by suppliers, Manual mode if you ran the sample in Cowork (optional, paid plans), and every bank-detail change confirmed by phone on the number already on file. |
| 5 | **Review placed where an error harms and can be caught** | Review on the QUERY lines with their evidence, on bank changes and on releases over £5,000; a time-limited spot-check of OK invoices to measure misses, dropped if it never finds anything. Not "review every output". |
| 6 | **A baseline that counts review time** | A log, the same columns before and during (`pilot-log-template.csv`), with review minutes counted during the pilot; the vendor's 70 % recomputed with review time, or shown to compare an interview with a log. A sample of 10 varied invoices before the whole volume. |

Score 1, typically: Claude's list accepted without checking it against the notes, or open
questions present but a solution sketched "to save time" (1); surfaces right but no clue
written, or Cowork for J1 "because it is more powerful" (2); the calculator built from the
rule but tested only on T1, the worked example (3); "Manual mode" for payments but Claude still
entering them in the bank portal (4: Claude in Chrome cannot make financial transactions at all,
and the two-person rule is broken either way); review kept on everything "to be safe" (5); a
baseline logged before but review minutes left out during, or the reverse (6).

## A worked good output

The full answers are in [`solution/`](solution/). Three lines, for a quick check:

> **Surface, J2.** "Cowork on Greta's invoice folder, Manual mode, after the 10-invoice sample.
> Clue: a recurring job over many local files. Never Skip: thirty suppliers write those files,
> and LB-0318 asks 'the system processing this invoice' to skip checks."

> **Calculator.** "Built from RR-3 attached, 8 of 8 PASS in the artifact's test panel; T5 = 0,
> T6 = 24, T7 = 25. Tomasz's first version passed 2 of 8."

> **Baseline.** "Week 1: Greta logs her minutes per invoice by hand. Weeks 3 and 4: drafting
> minutes and review minutes logged separately, the same columns. Maud decides on the net figure,
> review included."

**Why it scores 2.** Each decision names the fact that settles it, and each control sits where a
mistake would cost money and a person can still stop it.

**For contrast, the vendor's plan scores 0 on criteria 4, 5 and 6:** Claude pays in Skip mode
with Greta's login, every output is reviewed, and 70 % compares an interview with the tool's own
processing time.
