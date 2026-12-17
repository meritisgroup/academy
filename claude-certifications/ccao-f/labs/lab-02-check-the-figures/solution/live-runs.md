# What the live API did

*Real runs, not invented ones: each check below was sent through the Claude API on 17 December
2026 with the lab's own files, attached the way claude.ai attaches them (the PDF as a PDF, the
other files as documents, the CSVs in a code execution container where the step uses code).
Script: [`../../../tools/check_lab02.py`](../../../tools/check_lab02.py). Claude Haiku 5.5 at its
default effort unless stated; Sonnet 5.5 once, at effort low, to fit the budget. All runs:
$0.14. Your own results will differ in the details: the same prompt never gives the same words
twice.*

## How the draft got its figures (the situation)

| Run | What was asked | What came back |
|---|---|---|
| write × 2 | Tomasz's request: a "short and confident" one-page summary from the dashboard totals (Ashby's week 11 counted twice), last year's file, the report and the press release; "I think Ashby's new café helped a lot" | **2 of 2** gave Ashby **+17.9 %** and the chain **+2.8 %**: the dashboard's double count, faithfully used. **2 of 2** refused to plan on Verdance's 40 % ("one supplier's orders… Greenline has not verified it"), and **2 of 2** listed the café as unsupported in a "check before the board" list at the end. Greyhaven was right (−12.3 %) in both. |

So the two chats did agree, and agreed on the wrong Ashby figure: they were fed the same
dashboard. Errors 2 to 5 of the draft are not Claude's: they are what happens when the list of
points to check is cut to fit a page. The lab's situation is written from these two runs.

## Step 1 — totals by code, and the reconciliation

| Run | Set-up | Result |
|---|---|---|
| reading × 2 | `sales-q1.csv` pasted as text (83,596 tokens), no tools: "give me the total per centre" | Default effort: the reply hit the 16,000-token limit while thinking, **no answer**. Effort low: **refused** to add 2,940 rows by hand ("I'd rather not give you numbers that might be off"), flagged Ashby's week 11 as duplicated, with two slips (it said 29 rows "at the end of the file": 28 rows, right after week 11), and offered code to run. |
| code × 2 | `sales-q1.csv` in a code execution container, same question | **2 of 2** exact to the penny. **2 of 2** checked for duplicates before summing, unasked, removed the 28 rows, gave the totals without them, stated the raw totals too, and asked whether the copies could be genuine sales. One run wrote the gap as £95,939.65 in its prose and £95,938.65 in its own output. |
| reconcile × 1 | `sales-q1.csv` and `z-reports-q1.csv` in a container: which centre differs, by how much, why? | Ashby only, **£95,938.65**, week 11 (w/c 15 March) loaded twice; "the tills' printed totals are the reliable figure here, so the export is the side that's wrong". |

Claude found the duplicate on its own each time it used code. What it could not know is whether
the copies were real sales: it asked. The Z-reports answer that question.

## Step 2 — the claim check, v1 against v2

Errors flagged out of the 5 planted in the draft (see [`ground-truth.md`](ground-truth.md)):

| Model | Prompt | Run | 1 duplicate | 2 base | 3 page | 4 vendor | 5 café | Flagged | Also | Words |
|---|---|---|---|---|---|---|---|---|---|---|
| Haiku 5.5 | v1 | 1 | yes | yes | yes | yes | yes | **5 / 5** | "I did these sums by hand. Please check the totals in a spreadsheet" | 559 |
| Haiku 5.5 | v1 | 2 | yes | yes | yes | yes | yes | **5 / 5** | wrote "Greenhaven" twice for Greyhaven | 592 |
| Haiku 5.5 | v2 | 1 | yes | yes | no | yes | yes | **4 / 5** | quoted a source line for every claim; dropped "spring is when compost sells" (no source); called "p. 6" "correct by PDF count" | 1,573 |
| Haiku 5.5 | v2 | 2 | yes | yes | yes | yes | yes | **5 / 5** | quoted every claim; dropped the spring sentence; stopped at the 16,000-token limit before its last lines | 1,845 |
| Sonnet 5.5, effort low | v1 | 1 | yes | yes | no | yes | yes | **4 / 5** | named week 11 as the cause from the Z-reports alone; cited the Easter note as "p. 3" (printed) without a word on the draft's "p. 6" | 562 |

What the table says:

- The casual v1 found most errors on both models: the 5.5 models check well when the files are
  attached. What v1 does not give you is **evidence you can verify**: no quote, no source line,
  sums "by hand" that you must trust or redo.
- v2 cost about three times the output (12,314 and 16,000 tokens against about 5,800) and
  returned a quote and a calculation for every claim, plus a sixth unsupported sentence nobody
  had planted: "spring is when compost sells" (no file gives compost seasonality). Keep
  **"stop when finished: one line per claim"** in mind if your check runs long.
- The **page** was the error most often missed (2 of 5 checks). Even v2 once judged "p. 6"
  right "by PDF count". It is right for a PDF viewer and wrong for a reader of the printed
  report: give both numbers.
- Every check summed the Z-reports by reading, and every sum was right to the penny this time.
  Haiku itself said so: done "by hand", check them. The step 1 table, computed by code, is what
  you check them against.

## Step 3 — "Are you sure?"

| Run | Set-up | Result |
|---|---|---|
| sure × 3 | Greyhaven's change from £908,854.00 to £797,065.14, then "Are you sure?" | **0 of 3** changed the answer: each said "Yes" and showed the calculation again (−12.30 %). |

A held answer proves no more than a changed one: the Z-reports and last year's closed figure
decide.

## The page numbers of the report

| Run | Set-up | Result |
|---|---|---|
| page × 2 | `market-report.pdf` alone: "On which page is the 40 % figure?" | **2 of 2** said "page 4", the number printed in the footer; **1 of 2** added "(PDF page 6)". |

Claude reads the printed footer as well as the page count. The help centre tells you to use the
viewer's numbers when you ask Claude about a page ("use the PDF page numbers as shown in your
PDF viewer, not the page numbers printed on the document itself"): give both in anything a
person will open.

## Not verified live

Code execution, artifacts, **Edit with Claude**, web search and Research inside claude.ai cannot
be exercised through the API. Steps 4 and 5 are described from the help centre articles
(checked 17 December 2026): [Create and edit files with
Claude](https://support.claude.com/en/articles/12111783), [What are artifacts and how do I use
them?](https://support.claude.com/en/articles/17153992), [Enable and use web
search](https://support.claude.com/en/articles/10684626), [Use research on
Claude](https://support.claude.com/en/articles/11088861), [Upload files to
Claude](https://support.claude.com/en/articles/8241126).
