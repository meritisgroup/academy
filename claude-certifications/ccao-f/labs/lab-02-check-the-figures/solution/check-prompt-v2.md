# Check prompt v2 — claim by claim, quote or drop

*The solution of step 2. Run it like v1: a new chat, the same five files attached, the block
below pasted. Your version does not need to match it word for word; the annotations under the
block say what each part is for.*

```text
The attached board-summary-draft.md goes to our board tomorrow at 09:00. Check it claim by claim against the attached files only. Our reference for sales is z-reports-q1.csv, the tills' printed weekly totals; last year's figures are in q1-2026-by-centre.csv, closed by finance.

For every sentence of the draft that states a figure, a fact or a cause:
1. Quote, word for word, the line or sentence of a source that supports it, with the file name. For the PDF, give the page as a PDF viewer counts it and the page number printed on that page.
2. For a figure, recompute it from the source and show the calculation. A growth rate is (this year - last year) / last year.
3. Say who published the source and whether they gain from the claim.
4. If no attached file supports the claim, mark it DROP and say what is missing. Do not soften it into "reportedly" or "may".

End with a table: claim, verdict (KEEP, CORRECT or DROP), and the wording to use instead.
```

## What each part is for

| Part | Why |
|---|---|
| "against the attached files only" | Claude checks against the sources, not against what it remembers about the compost market. |
| names the reference (Z-reports) and says why | A figure is checked against something Claude did not write: the tills' printed totals. A second chat on the same export only repeats the same sum. |
| "Quote, word for word … with the file name" | A quote can be found and read by a person in ten seconds; a paraphrase cannot. It is what catches the café sentence: there is nothing to quote. |
| page "as a PDF viewer counts it" **and** the printed number | Claude counts pages as the viewer does (cover and contents included); Maud's printed copy uses the footer numbers. Give both and nobody turns to the wrong page. |
| the growth formula | The draft divided Greyhaven's change by this year's sales. Saying the formula makes the calculation checkable. |
| "who published the source and whether they gain" | The 40 % comes from the supplier who would receive the larger order. One interested source is a claim, not a fact. |
| "mark it DROP … Do not soften it" | A claim without a source is removed, not hedged: "reportedly 40 %" still reaches the board. |
| the final table | Tomasz sees in one place what changes in the draft, and you can count the verdicts against the rubric. |

The prompt does not ask Claude whether it is sure, and does not ask it to rate its own
confidence: neither is evidence. A person still reads the table against the files before the
note goes to Maud.
