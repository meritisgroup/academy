# The pilot plan Maud can sign

*The solution of step 4: the vendor's plan ([`../materials/vendor-proposal.md`](../materials/vendor-proposal.md)),
rewritten. One page, for Maud, by 14 May 2027.*

## What the vendor proposed, and what is wrong with each part

| Vendor's plan | The problem | Our plan |
|---|---|---|
| A nightly **scheduled** Cowork task on Greta's laptop at 23:00 | Scheduled tasks "run in the cloud"; files on a computer need the Desktop app "open and connected", and a scheduled task that cannot reach them "may wait for your answer or finish without the tool". The night run would find no folder. | Greta starts the check herself when she opens the batch, twice a week. |
| **Skip mode** ("Skip all approvals"), so nothing waits | Skip is for when you "completely trust every action, connector, file, app" involved. Thirty suppliers write these files; invoice LB-0318 addresses "the person or system processing this invoice" and asks it to skip checks. | **Manual** mode on the sample: Claude asks before each action. At most Auto later, never Skip. |
| Claude **pays** the invoices through the bank portal with Greta's login, over £5,000 included | A money move. Claude in Chrome cannot "make purchases or financial transactions" in any mode; using Greta's login breaks the auditors' two-person rule: Maud releases anything over £5,000. | Claude **checks**; Greta approves in LedgerLine and prepares the Thursday run; Maud releases over £5,000. Claude never touches the bank portal. |
| The team **reviews every output** each morning | Review spread over everything catches less where it matters: three overpayments came from three specific misses. | Review where an error harms and a person can catch it (below). |
| **All 120 invoices** from day one, "a sample would only delay the savings" | A misread layout or a missed check repeats on every invoice that shares it. | **10 varied invoices** first (the sample in `invoice-sample/`), then two weeks of real invoices checked both ways. |
| **70 % saved**: 12 minutes (an interview) against 3.6 (the tool's own processing time) | Two different measures, and the review time is not counted at all. If Greta's review takes 5 minutes, 3.6 + 5 = 8.6 minutes: 28 % saved, not 70 %. | A baseline **logged** the same way before and during, review time included. |

## Our plan

**Scope.** Job J2 only: matching invoices to delivery notes and price lists and listing the
queries. Not payment, not supplier records.

**Week 1 (3 to 7 May): baseline.** Greta logs every invoice she checks by hand in
`pilot-log-template.csv`: phase `before`, her minutes in `drafting_minutes`, `review_minutes` 0,
the discrepancies she finds. Target: 30 invoices.

**Week 2 (10 to 14 May): the sample.** The 10 varied invoices with check prompt v2, in a chat
(any plan) or in Cowork on the folder in Manual mode (Team). Pass mark: the 5 queries of the
ground truth found, no OK invoice paid by mistake, the bank change stopped. If a check is missed,
fix the prompt and rerun the same 10, one change at a time (lab 1).

**Weeks 3 and 4 (17 to 28 May): in parallel.** Every invoice checked by Claude, then by Greta as
today. Log phase `during`: `drafting_minutes` = preparing and running the check, `review_minutes` =
Greta reading the queries and opening the source documents. Anything Greta finds that Claude did
not goes in `discrepancies_missed_found_later`.

**Where review goes.**
- Every **QUERY** line, against the evidence quoted: that is where money is at stake.
- Every **bank-detail change**, by phone on the number already on file, before any payment.
- Every payment over **£5,000**, released by Maud, as the auditors require.
- During the pilot only: 1 OK invoice in 10, opened in full, to measure what Claude misses. If
  that spot-check finds nothing in four weeks, drop it: a review that never catches anything
  costs time and protects nothing.

**What Maud decides on, 31 May.** Minutes per invoice before and during, **review included**;
discrepancies found and missed, against Greta alone; whether Greta's stand-in can run the check
in August. Sign the vendor's set-up only if the net time and the missed count beat the baseline.

**What we tell people.** The measured time saved and the error counts on the real invoices,
where people stay in the loop (queries, bank changes, releases), and what Claude cannot see:
paper invoices still in the internal post, and delivery notes not yet scanned.
