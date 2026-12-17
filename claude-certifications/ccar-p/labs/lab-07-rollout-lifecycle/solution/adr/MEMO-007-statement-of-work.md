# Memo — The statement of work for VRD-221: what we can promise

- **To:** Oren Vale (Quillmoor Therapeutics), Rafael Duarte (Verdanne)
- **From:** the Safety Desk architect
- **Date:** 2027-02-26 (fictional)

**Five clauses and the launch checklist change before signature on 1 March.** As drafted, they promise things no
one can check or that Anthropic does not let us keep; each rewrite promises something we measure and report.

**3.1, "Claude Sonnet 5.5 for the five-year term."** No model is offered for five years: Anthropic retires models,
with at least 60 days' notice, and Sonnet 5.5 is listed as retiring "not sooner than" 28 September 2027, which is
the earliest date, not a promise. *Instead:* Sonnet 5.5 at launch; when a retirement is announced, we move to the
recommended replacement within the notice, after the replacement passes the six agreed criteria of the February
release report, and you receive the results before the switch.

**3.2, "deterministic answers (temperature set to 0)."** The same report can give slightly different wording from
one run to the next, even with the model setting that narrows the variation at its lowest, and the newest version of the
platform no longer accepts that setting at all. *Instead:* at each
release we rerun the agreed evaluation set (Annex B) and report every criterion against its tolerance band.

**3.3, "always cites the source documents" and 3.4, "never misses a serious case."** These describe what the model
does every time; we can measure how often, not guarantee always. *Instead:* we report the measured citation rate
and serious-case recall at each release, with the bound each must meet; every serious narrative is still signed by
a Verdanne physician (2.2) and every miss on the evaluation set is reviewed by Dr. Kaya (3.5).

**4.2, "No Sponsor data is retained."** Even under our HIPAA arrangement, Anthropic may keep data where the law
requires it (the documentation states no period) and the inputs and outputs of a session its safety systems flag, for
up to 2 years. *Instead:* data is retained only as the arrangement documents, with those two exceptions written out.

**Launch checklist.** It has rate limits but no spend limit; a looping job in February ran 47 minutes before anyone
stopped it. *Added:* a monthly spend limit on each sponsor workspace, below the organisation's, and the halt
procedure that goes with it.

**Unchanged:** 2.2 (a physician signs every narrative) and 3.5 (measured recall, misses reviewed): a person keeps the
first, and the second is already a measurement.

*Facts from Anthropic's model deprecation, glossary and data retention pages, read 17 Dec 2026; Yuki Tanaka re-reads
them before signature and at each deprecation notice.*
