# Lab 1 — ADR-001 self-check

Score your ADR before you open `solution/adr/ADR-001-solution-design.md`. One point per criterion that a
colleague could verify by reading your ADR alone. 6 of 8 or more: ready for Astrid's signature.

| # | Criterion | Observable in the ADR |
|---|---|---|
| 1 | Every requirement has a source | Each line of "Requirements stated" names who stated it or the file it comes from; nothing is assumed (no "probably", no invented volume). |
| 2 | One decision per workload | All seven workloads appear in "Decision" with a pattern, a surface, an organisation and a gate. |
| 3 | Simplest pattern, justified by a property | Each pattern is tied to a stated property (`steps_known_in_advance`, `open_ended`, `tightly_coupled`…); every multi-agent choice says why a single call or a single agent does not meet the requirement. |
| 4 | Each rejected option ruled out by a fact | At least the vendor's three proposals (one multi-agent system, Batches for intake, automatic submission) are rejected with a fact and its source, not with a preference. |
| 5 | Eligibility cited with its date | Every "eligible / not eligible" statement names the feature eligibility table and its check date (or the BAA), and the ADR says the signed BAA prevails over the table. |
| 6 | The person and the role are named | The irreversible action names the accountable role (the safety physician) and says the model's confidence does not remove the approval. |
| 7 | Consequences include what it costs | At least two real costs of the decision: the batch discount lost on PHI, a second organisation to run (keys, limits, spend), reviewer time. |
| 8 | Review trigger is observable | At least one trigger someone could notice without the author (e.g. "Message Batches marked HIPAA-eligible on the API and data retention page", "intake volume above 5,000 per day"). |

## A worked "good" excerpt

> **What rules each rejected option out.** *Nightly intake backlog on the Message Batches API.* Intake reports are
> PHI (Ngozi, go-live review, 11 Jan) and run in `verdanne-phi`, which has HIPAA readiness. Batch processing is
> "HIPAA eligible: No" in the feature eligibility table of *API and data retention* (checked 17 Dec 2026): the
> API answers `400` for the whole request in a HIPAA organisation. Moving the backlog to `verdanne-general`
> would send PHI outside the BAA. The 4-hour triage deadline (Rafael) would also rule it out on its own: a batch
> may take up to 24 hours. Rejected; intake stays on the Messages API in `verdanne-phi`.

What makes it good: one option, two independent facts, each with its source and date, and what happens if you
try anyway. What would make it weak: "Batches is not suitable for sensitive data."
