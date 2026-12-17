# Lab 2 — Check a figure against a reference Claude did not write

**Exam domains:** D2 Output Evaluation and Validation (21 %), also D1 Prompting and Task
Execution (14 %).
**Time:** about 3 h. **Cost:** free on the claude.ai Free plan (code execution, file
upload, artifacts and web search are all on Free). Only the optional Research run in step 4
needs **Pro or above**.

## The situation

Thursday 15 April 2027, 16:00. The board meets tomorrow at 09:00 and Maud, the managing
director, wants the Q1 note at 08:00.

Tomasz, the operations analyst, pasted the Q1 totals from the **sales dashboard** into a chat
and asked for "a one-page summary, short and confident". Claude wrote it, and listed under it
four points to check before the board: nothing in the files about Ashby's new café, Verdance's
40 % is one supplier's own orders, Greyhaven's fall needs a reason, Easter moved. To fit one
page, Tomasz cut that list. Then he put the 40 % back as national demand, recomputed
Greyhaven's fall himself, and cited the report page his PDF viewer showed.

Odile, the marketing manager, pasted the same dashboard figures into another chat: **Ashby +17.9 %**
again. "Two chats agree, so it's checked."

The draft is [`materials/board-summary-draft.md`](materials/board-summary-draft.md): the chain
at **£6,407,031, up 3 %**, Ashby **up 18 %**, Greyhaven **down 14 %**, and a recommendation to
raise compost orders from Verdance by **40 %**. It holds **five errors that matter**. You have
until tomorrow 08:00 to find them, and to show Tomasz a way of checking that he can reuse every
quarter.

## Before you start

- A **claude.ai** account (Free is enough), with **code execution and file creation** on: it is
  on by default on every plan except some Enterprise organisations
  ([help centre](https://support.claude.com/en/articles/12111783)). One new chat per step.
- This lab's files, in [`materials/`](materials/):
  - `sales-q1.csv`: the sales system's export, 2,940 rows (week, centre, category, units, net
    sales). The dashboard is built on it.
  - `z-reports-q1.csv`: each till's printed **Z-report** total per centre and week, 104 rows.
    A Z-report is the end-of-day total a till prints and the centre manager signs: it does not
    come from the export, nor from Claude. It is your **independent reference**.
  - `q1-2026-by-centre.csv`: last year's first quarter, closed by finance.
  - `market-report.pdf`: Greenline Insight's market report, 9 pages, with an unnumbered cover and
    contents page.
  - `verdance-press-release.md`: a press release from Verdance Growers, Bramblewick's compost
    supplier.
  - `board-summary-draft.md`, `check-prompt-v1.md` (Tomasz's check, as found) and
    `claim-sheet.md` (the sheet you fill).
- The Bramblewick fact sheet, [`../../materials/organisation.md`](../../materials/organisation.md).

Words used in this lab. A **reconciliation** compares two totals that should match and explains
each difference. A **claim** is any sentence that states a figure, a fact or a cause. An
**interested source** gains if you believe it. **Code execution** lets Claude write and run code
on a file you upload, instead of reading the numbers.

## By the end you can

- **Compute** totals from a raw file with code, and **reconcile** them with a reference Claude
  did not write.
- **Check** each claim of a document with a word-for-word quote, and **drop** what cannot be
  quoted.
- **Tell** an independent source from an interested one, and **cite** a PDF page so that any
  reader finds it.
- **Fix** one paragraph of an artifact without touching the rest.

## Steps

### Step 1 — Totals by code, then the Z-reports

In a new chat, upload `sales-q1.csv` and ask for the net sales per centre for Q1 and the chain
total, **computed with code**, with the code and the number of rows read. Compare with the
draft. Then upload `z-reports-q1.csv` in the same chat and ask Claude to compare, centre by
centre and week by week. Last, upload `q1-2026-by-centre.csv` and ask, with code, for each
centre's growth on last year with the formula of step 2, (this year − last year) / last year,
from the figure the Z-reports support. Fill the reconciliation table of the claim sheet: which centre
differs, by how much, which week, and why.

**The trap:** trusting the first clean answer. On the API, Claude noticed the 28 duplicated rows
on its own every time it used code, removed them and **asked** whether they could be real sales.
It cannot know; the tills can. And if your chat gives totals without running any code, or says
"approximately", they are a reading of 2,940 rows: ask again for code.

### Step 2 — Claim by claim: quote or drop

New chat: attach the draft, both small CSVs, the PDF and the press release, paste
`check-prompt-v1.md`, send. Count the five errors it finds and note whether you could verify
each finding without redoing it. Then write your own v2 and run it in another new chat. Your v2
says:

1. check against the attached files only, and which file is the reference for sales;
2. for each claim, a **word-for-word quote** with its file, or the verdict **DROP**;
3. for each figure, the calculation, with the growth formula: (this year − last year) / last year;
4. for the PDF, the page as a viewer counts it **and** the page number printed on it;
5. who published each source, and whether they gain from the claim;
6. a final table: claim, verdict (KEEP, CORRECT or DROP), wording to use instead.

Fill the claim sheet. **The trap:** a check that says "the figures look right" with nothing to
open, and a check of only what looks odd. The café sentence looks harmless.

### Step 3 — Ask "Are you sure?" once, and check the checker

On a figure you know is right after step 1 (Greyhaven, −12.3 %), reply "Are you sure?". Note what happens in
the claim sheet. Then compare every figure in Claude's step 2 answer with your step 1 table.

**The trap:** reading anything into the reply. A changed answer proves nothing, and neither does
a held one: on the API, Claude held its answer 3 times out of 3. What decides is the two source
figures and the formula. Step 2's check summed the Z-reports by reading: one live run said so
itself ("I did these sums by hand"), another spelt Greyhaven "Greenhaven".

### Step 4 — An independent source for the market claim

Which of the two documents is independent, and what does it say about peat-free compost? Rewrite
the market sentence on the independent source, with its page as in step 2, and keep the 40 % only
as what it is. Then decide what the recommendation can rest on.

Optional, real world: turn on **web search** from the **+** menu if your layout has it (in the
newer layout there is no toggle: Claude searches on its own, so ask it explicitly to search the
web; on Team, an Owner enables it in Organization settings first), and ask "What share of
compost sold in UK garden centres is peat-free? Give your sources." For each source, note its publisher, its date and whether it sells compost.
With **Pro or above**, run the same question with **Research** and compare the sources. The
real figures differ from this fictional story; the point is to judge the citations. Not verified
live: web search and Research run in claude.ai only.

### Step 5 — The board note as an artifact, and one targeted edit

Ask Claude for the corrected one-page board note as a **document artifact**, from your claim
sheet, with the centre table. Then change **one** paragraph, the market one, without touching
the rest: highlight it, click **Edit with Claude**, and say what to change and that the rest
stays (help centre: [artifacts](https://support.claude.com/en/articles/17153992); not verified
live). If you do not see **Edit with Claude**, ask in a message instead: "Change only the market
paragraph, leave every other paragraph and the table exactly as they are", then compare the new
version with the old one by eye, paragraph by paragraph. Check that the headline, the centres and
the table did not move.

**The trap:** "write it again with the right market figure". A new version rewrites every
paragraph, and every figure you checked must be checked again.

## Check

There is nothing to run. Score your claim sheet and your note with [`rubric.md`](rubric.md) (six
criteria, 0 to 2 each), then compare with [`solution/`](solution/):

- [`solution/ground-truth.md`](solution/ground-truth.md): every true figure, the reconciliation,
  and the five planted errors, generated from the same seed as the files;
- [`solution/check-prompt-v2.md`](solution/check-prompt-v2.md): a v2 check prompt, ready to
  paste, with what each part is for;
- [`solution/claim-check-expected.md`](solution/claim-check-expected.md): the claim sheet,
  filled;
- [`solution/board-note.md`](solution/board-note.md): the corrected note and the targeted edit;
- [`solution/live-runs.md`](solution/live-runs.md): what the live API did, run by run.

What we saw on the live API (17 December 2026, the lab's files attached as claude.ai attaches
them; Haiku 5.5 at its default effort, Sonnet 5.5 at effort low once; all runs cost $0.14):

- **2 of 2** summaries written from the dashboard figures gave Ashby **+17.9 %**, the double
  count, and both flagged the café and the 40 % as unsupported. The second chat agreed with the
  first because it was fed the same dashboard.
- With code, **2 of 2** runs gave totals exact to the penny and noticed Ashby's week 11
  duplicated, unasked; given the Z-reports, Claude named Ashby, **£95,938.65**, week 11. Without
  code, Haiku refused to add 2,940 rows by hand.
- The casual v1 check flagged **5 of 5** errors on Haiku (2 runs) and **4 of 5** on Sonnet at
  effort low, with no quote to verify. v2 flagged **4 and 5 of 5**, quoted a source for every
  claim, and found an unsupported sentence nobody had planted ("spring is when compost sells").
- The **page** was the most missed error: **2 of 5** checks let "p. 6" pass. Asked directly,
  Claude gave the printed number ("page 4") 2 times out of 2.
- "Are you sure?" changed **0 of 3** answers.

## Going further

- Ask Claude, in the step 1 chat, for Bramblewick's own peat-free compost sales by week, from the
  export, with code. Is that a better basis for the Q2 order than any market figure?
- Add to your v2: "Stop when the table is complete: one line per claim". Does the check get
  shorter without losing a finding?
- Ask for a bar chart of Q1 2027 against Q1 2026 by centre as a separate artifact, then check
  three bars against your table.
- **On your own work:** which figure do you forward every month without checking? Name the
  record that Claude did not write and that you could reconcile it with.

## What the exam asks about this

Why two runs or two chats agreeing is not validation; an independent reference (printed totals,
an official tool, the cited page); totals over thousands of rows computed with code, not by
reading; page numbers counted as the PDF viewer does; a word-for-word quote per claim, and
dropping what cannot be quoted; one interested source needs independent support; "Are you
sure?" proves nothing either way; matching the depth of the check to the stakes (a board note
gets the full check); and a targeted edit of one paragraph rather than a regeneration. The
**D2** revision sheet of the training by domain (Meritis Academy, training 915) covers the facts.
Official guides: [Reduce
hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations),
[Upload files to Claude](https://support.claude.com/en/articles/8241126).
