# Statement of work — Safety Desk services for VRD-221 (draft 3)

Between Quillmoor Therapeutics ("the Sponsor") and Verdanne Clinical Research ("Verdanne"). Drafted by Oren Vale,
study director, 24 February 2027, for signature on 1 March 2027. Fictional teaching document.

## 1. Term

1.1 This statement of work runs for five years from 1 March 2027.

## 2. Services

2.1 Verdanne receives the adverse-event reports of the VRD-221 trial sites, extracts and triages them, drafts the
case narratives and submits serious cases to the competent authorities.

2.2 Every serious case narrative is signed by a Verdanne safety physician before it is submitted.

## 3. Technology

3.1 Verdanne uses Claude Sonnet 5.5 for the five-year term of this statement of work.

3.2 The Safety Desk gives deterministic answers: the same report always yields the same extraction (temperature
set to 0).

3.3 Every narrative draft always cites the source documents it relies on.

3.4 The triage model never misses a serious case.

3.5 Verdanne reports, at each release, the serious-case recall and the field accuracy measured on the agreed
evaluation set of Annex B; every miss is reviewed by Dr. Elif Kaya before the release.

## 4. Data protection

4.1 Protected health information is processed only in Verdanne's HIPAA-ready organisation, under its business
associate agreement with Anthropic.

4.2 No Sponsor data is retained by Anthropic or by Verdanne after processing.

## 5. Launch checklist

- Organisations and workspaces created, one workspace per sponsor (ADR-006).
- Rate limits set for each sponsor workspace.
- Evaluation baseline of Annex B run and signed by Yuki Tanaka.
- Runbook handed to the Verdanne on-call team.
