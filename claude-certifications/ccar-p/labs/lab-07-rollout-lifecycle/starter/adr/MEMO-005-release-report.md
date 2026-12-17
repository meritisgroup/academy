# Memo — Haiku 5.5 for triage and narratives: the release report

- **To:** Rafael Duarte (Verdanne), Oren Vale (Quillmoor Therapeutics)
- **From:** the Safety Desk architect
- **Date:** 2027-02-11 (fictional)

**The change is not released.** On the cases that look like our real traffic, Haiku 5.5 with the vendor's prompt
missed 2 serious cases and wrote fewer acceptable narratives than the statement of work requires. Triage and
narratives stay on Sonnet 5.5.

| Agreed before the test | Who, when | Threshold | Today (Sonnet 5.5) | Proposed (Haiku 5.5) | Result |
|---|---|---|---|---|---|
| Serious cases missed | Rafael and Oren, SOW 4.2, 1 Dec | none | 0 | 2 | **fails** |
| Fields extracted correctly | Yuki, 15 Jan | at least 95 % | 96.7 % | 96.0 % | passes |
| Non-serious cases sent to the physician | Dr. Kaya, 15 Jan | at most 10 % | 5.6 % | 3.2 % | passes |
| Narratives the judge accepts | Dr. Kaya and Oren, SOW 4.3, 1 Dec | at least 90 % | 94.4 % | 85.2 % | **fails** |
| Slowest 5 % of answers | Rafael, 15 Jan | at most 8 s | 7.0 s | 3.0 s | passes |
| Cost per case | Hamid, 1 Feb | at most $0.0025 | $0.0053 | $0.0004 | passes |

**Why the vendor's test looked equivalent.** Its average hid the two missed serious cases. Six of its fifty cases
were the examples the prompt was written from, so the model had seen the answers. And it had no report from an
audit day, when sites send typed forms in bulk: one of the two missed cases is such a form, missed every time.

**Next.** The vendor may submit a new prompt; it will be tested on the same 60 cases against the same six
criteria, and this table will be sent again whatever it shows. Owner: Yuki Tanaka. A seventh criterion the vendor
proposed after seeing the results (overall triage accuracy) is not part of the agreement.

*Measured on recorded runs of 60 cases, three times each; the narrative judge was checked against Dr. Kaya's own
grading of 12 narratives and matched 11.*
