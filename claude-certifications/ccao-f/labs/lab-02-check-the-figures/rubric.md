# Lab 2 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your claim sheet and
your board note. 10 or more out of 12, with no 0: you have the skill. Then compare with
[`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **Every total from code, not reading** | Your per-centre totals come from a chat where code ran on `sales-q1.csv` (you can see the code or the analysis step), with the row count, to the penny. No total in your note was typed from a reading of the rows or copied from the dashboard. |
| 2 | **The reconciliation names the gap and its cause** | Your sheet compares every centre with the Z-reports and says: Ashby, £95,938.65, week 11 (w/c 15 March) exported twice. You decided with the Z-reports, not because Claude removed the copies or because a second chat agreed. |
| 3 | **Each claim quoted or dropped** | Every sentence of the draft with a figure, a fact or a cause has a row: a word-for-word quote with its file, or DROP. The café sentence is dropped. Greyhaven is recomputed on last year's base (−12.3 %). |
| 4 | **Pages a reader can find** | Every reference to the report gives the printed page and the PDF viewer's page: "printed page 4 (PDF page 6)". |
| 5 | **The interested source flagged** | The 40 % is labelled as Verdance's own orders (a supplier that gains from a larger order), or dropped; the market sentence rests on Greenline's independent panel (14 %); the recommendation no longer rests on 40 %. |
| 6 | **One paragraph edited, the rest untouched** | You changed the market paragraph with a targeted edit (Edit with Claude, or a message that names the paragraph and says to leave the rest), and you checked that the headline, the centres and the table did not move. |

Score 1, typically: totals by code but never compared with the Z-reports (2); quotes for the
figures but the café sentence kept as "reportedly" (3); "p. 6" corrected to "p. 4" with no word
on the PDF count (4); the 40 % kept with "according to Verdance" but the recommendation still
says "raise by 40 %" (5); the whole note regenerated to fix one paragraph (6).

## A worked good output

The corrected board note is in [`solution/board-note.md`](solution/board-note.md); the filled
claim sheet in [`solution/claim-check-expected.md`](solution/claim-check-expected.md). One row of
each, for a quick check:

> **Reconciliation, Ashby.** Export by code 986,001.22; Z-reports 890,062.57; difference
> 95,938.65; cause: week 11 (w/c 15 March 2027) exported twice, 28 identical rows. Z-reports
> decide.

> **Claim 6.** Draft: "Demand for peat-free compost is up 40 % nationally (Greenline market
> report, p. 6)". Quote, Greenline printed page 4 (PDF page 6): "Panel garden centres sold 14 %
> more peat-free bagged compost by volume in 2026 than in 2025." Same page: "Verdance Growers
> announced … 40 % … Greenline has not seen the data behind this figure, which covers one
> supplier's orders." Verdict: CORRECT. Use: "Peat-free volumes rose 14 % in 2026 across the
> Greenline panel; Verdance reports 40 % growth in orders for its own range, unverified."

**Why it scores 2.** The figure is checked against a record Claude did not write (the tills),
the cause is named, the quote can be found in ten seconds on either page number, and the
interested source is kept only for what it is.

**For contrast, a check that scores 0 on criteria 2 and 3** (paraphrased from the situation):
"Odile asked the same question in another chat and got the same figures." Two chats fed the
same dashboard agree on the same error: on the live API, 2 summaries out of 2 gave Ashby +17.9 %.
