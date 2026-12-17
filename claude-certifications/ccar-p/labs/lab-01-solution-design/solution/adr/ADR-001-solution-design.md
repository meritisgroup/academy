# ADR-001 — Safety Desk solution design

- **Status:** accepted (reference answer of lab 1)
- **Date:** 2027-01-15 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Ngozi Adeyemi (DPO), Rafael Duarte (pharmacovigilance),
  Dr. Elif Kaya (safety physician).

## Context

The Safety Desk goes live for Quillmoor Therapeutics' VRD-221 trial. The previous vendor's draft runs all seven
workloads as one multi-agent system on Claude Managed Agents, sends the literature screening and the nightly
intake backlog to the Message Batches API for the 50 % discount, and submits cases to the authority automatically
above 0.95 model confidence. Astrid signs the architecture on Friday 15 January.

## Requirements stated

| Workload | Data | Volume, deadline | Other stated properties | Source |
|---|---|---|---|---|
| `ae-intake` | PHI | 600/day, 2,400 on audit days; within 4 h | fixed steps, result checkable in code | `workloads.json`, Rafael |
| `seriousness-triage` | PHI | every case, within 4 h | three categories, each its own queue; a missed serious case is the worst error | `workloads.json`, Rafael |
| `narrative-draft` | PHI | 40/day, within 48 h | one coherent text, the physician edits and signs | `workloads.json` |
| `authority-submission` | PHI | 40/day, within 7 days | irreversible, regulatory, safety physician accountable | `workloads.json`, Dr. Kaya |
| `literature-screening` | public | 3,000/week, within 7 days | abstracts independent, steps fixed | `workloads.json` |
| `signal-investigation` | pseudonymised | a few per month, 72 h, hours each | open-ended, parallel sub-questions, long-running | `workloads.json` |
| `site-query-assistant` | public protocol | 300/day; first words within 2 s | interactive, one coherent answer | `workloads.json` |

`verdanne-phi` has HIPAA readiness under Anthropic's BAA; `verdanne-general` is standard (Ngozi). HIPAA readiness
is enforced per organisation and is permanent once enabled.

## Options

- Platform: (a) one Managed Agents deployment for everything (vendor); (b) Messages API in `verdanne-phi` for PHI,
  and in `verdanne-general` the surface each non-PHI workload's deadline allows (Messages API, Batches, Managed
  Agents).
- Patterns per workload: single call, chaining with a gate, routing, orchestrator-workers, single agent.
- Submission: (a) automatic above 0.95 confidence (vendor); (b) the safety physician approves each submission.

## Decision

| Workload | Pattern | Surface, organisation | Gate |
|---|---|---|---|
| `ae-intake` | chaining with a gate (extract, check in code, code against VTERM) | Messages API, `verdanne-phi` | sampled review |
| `seriousness-triage` | routing (serious / non-serious / physician review) | Messages API, `verdanne-phi` | sampled review |
| `narrative-draft` | single call | Messages API, `verdanne-phi` | the physician edits; her signature is the submission gate |
| `authority-submission` | chaining with a gate | Messages API, `verdanne-phi` | **named approver: the safety physician**, every case |
| `literature-screening` | single call per abstract | Message Batches API, `verdanne-general` | sampled review |
| `signal-investigation` | orchestrator-workers | Claude Managed Agents, `verdanne-general` | none on the report; a person reads it |
| `site-query-assistant` | single agent with a protocol search tool | Messages API with streaming, `verdanne-general` | none (no action) |

## What rules each rejected option out

- **One multi-agent system for everything.** Only `signal-investigation` is open-ended with parallel
  sub-questions (`workloads.json`). The narrative and the site answers are tightly coupled: split into agents,
  each would need the others' context. Intake and triage have fixed steps: an orchestrator would plan what is
  already known, at a multiple of the cost and latency.
- **Managed Agents for PHI workloads.** Claude Managed Agents: HIPAA eligible "No" (Details: "Applies to all Managed
  Agents sub-features") (feature eligibility table, *API and data retention*, checked 17 Dec 2026). Sessions also persist
  transcripts until deleted.
- **Message Batches for the intake backlog.** Batch processing: "HIPAA eligible: No" (same table, same date); in
  `verdanne-phi` the API answers `400`. Independently, the 4-hour triage deadline rules it out: a batch may take
  up to 24 hours.
- **Moving PHI workloads to `verdanne-general` to use Batches or Managed Agents.** That organisation has no BAA
  coverage: PHI would leave the arrangement. Not an option.
- **Messages API for the literature screening.** Possible, but the 7-day deadline lets the work wait, the data is
  public, and Batches costs 50 % of standard prices: the cheaper surface meets every stated requirement.
- **Automatic submission above 0.95 confidence.** A submission cannot be withdrawn (`workloads.json`) and Dr. Kaya
  is accountable for it. A confidence score is the model's estimate, not an accountable person; 0.99 does not
  change either fact.

The signed BAA, not the eligibility table, is the source of truth for coverage; the table was checked against it
by Ngozi on 15 January.

## Consequences

- Two organisations to run: two sets of keys, rate limits and spend limits, and no prompt cache shared between
  them.
- No batch discount on 2,400 audit-day reports: intake capacity must be sized for real time (lab 4).
- Structured outputs in `verdanne-phi`: the JSON schema is cached apart from the prompt, so it holds field names
  and fixed vocabularies only, never patient data.
- Dr. Kaya approves 40 submissions a day, up to 160 on a peak day: her time is a capacity to plan, and her
  absence needs a named deputy with the same role.
- The signal investigation runs on pseudonymised counts only; re-identifying data stays in `verdanne-phi`.

## Review trigger

- A row of the feature eligibility table changes for Message Batches, Managed Agents, context editing or tool
  search (reopen: PHI workloads may move).
- Intake above 5,000 reports a day, or the triage deadline relaxed beyond 24 hours.
- A second sponsor joins the Safety Desk (exposure limits per sponsor, lab 6).
- The signal investigation needs non-pseudonymised data.
