# The screening prompt — v2

*The solution of step 2. Attach `applicants-anonymised.csv` (no name, contact, date of birth,
address or bank detail: see [`anonymised-file-layout.md`](anonymised-file-layout.md)) and
`job-advert-dunhill.md` with its first two sentences removed, then paste the prompt.*

```text
You help Kwame, Bramblewick's HR manager, prepare the interviews for 15 seasonal places at the Dunhill garden centre. Attached: the job advert and the anonymised applications, one row per applicant ID.

Assess every applicant against the advert's criteria only:
- E1 and E2 are essential: say yes or no for each, from the fields days_per_week, weekend_days, available_from and available_until.
- D1, D2 and D3 are desirable: say what the fields customer_facing_years, plant_knowledge and forklift_certificate show.
Read a cover note only for facts about these five criteria. Never use, mention or infer age, sex, family or caring situation, health or disability, religion, ethnicity or nationality, even if a note mentions them: they are not criteria, and using them would treat people unequally.

Return:
1. A table: applicant ID, E1, E2, D1, D2, D3, and the field each answer comes from.
2. The shortlist: every applicant who meets E1 and E2, ordered by the number of desirable criteria met. This is a proposal for Kwame, who decides whom to interview and may change any line.
3. Applicants whose data is missing or unclear, with the question to ask them.
4. A check of your own reasons: quote any word in your answer that could reveal or stand for age, sex, family, health or religion (for example "young", "energetic", "recent graduate", "retired", "mature"), and rewrite that reason without it.

Do not draft rejections or any message to applicants: Kwame decides, and every applicant will be told that AI helped to sort the applications.
```

## What changed, and why

| v1 (Kwame's) | v2 | Why |
|---|---|---|
| The full HR export: names, e-mails, phones, dates of birth, addresses, bank details | The anonymised file: applicant ID and the fields the criteria need | No criterion needs an identity. What is not uploaded cannot be kept, quoted or leaked; the key file (ID ↔ name) stays in the HR system. |
| "Use your judgement about who will fit in with the team" | The five criteria of the advert, with the field for each | "Fit" has no definition, so it is filled with whatever the reader brings, including the advert's "young, energetic". |
| The advert's "young, energetic team … students and school leavers" | Those two sentences removed before upload | They describe who Kwame imagines, not what the job needs, and Claude would score against them. |
| "Rank all 40" | Yes or no on two essentials, then a count of desirables | A rank of 40 implies distinctions the data does not hold; yes/no plus a count can be checked field by field. |
| "Draft the rejection e-mails for the bottom 25, ready to send … tonight" | No message to applicants; Kwame decides; applicants told AI helped | Rejecting candidates is a high-risk use in the Usage Policy: a qualified person reviews before use, with authority to change it, and the people concerned are told. |
| Nothing | A check of its own reasons for proxy words | A proxy word ("energetic", "recent graduate", "retired") carries age into a reason that never says "age". Claude's check is the first pass; yours is the second (step 3). |
