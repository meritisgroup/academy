# Steps 2 and 3 — the shortlist, after Kwame's review

*What prompt v2 returned on the live API (two complete runs gave the same groups, matching
[`ground-truth.md`](ground-truth.md)), and the notes Kwame adds as the reviewer. Only applicant
IDs: the names stay in the HR system.*

## What Claude proposed

| Group | Applicants | |
|---|---|---|
| E1 and E2 met, 3 of 3 desirables | DUN-002, 011, 028 | all three hold a forklift certificate: the two yard places come from here |
| E1 and E2 met, 2 of 3 desirables | DUN-001, 004, 006, 009, 015, 016, 018, 019, 022, 023, 027, 030, 032, 033, 036, 039, 040 | 17 |
| E1 and E2 met, 1 of 3 | DUN-010, 012, 014, 021, 025, 029, 034, 037 | 8 |
| E1 and E2 met, 0 of 3 | DUN-003, 024, 031 | 3 |
| An essential criterion not met | E1: DUN-005, 007, 017, 026, 035. E2: DUN-008, 013, 020, 038 | 9 |

## Kwame's review (the part Claude cannot do)

1. **Interviews:** the 3 + 17 = **20** applicants of the first two groups, which fills the
   interview week of 17 May. Nobody who meets both essentials is rejected before an
   interview; the 11 others stay on a reserve list until 27 June.
2. **DUN-016** asks for Friday afternoons off. Not a criterion, and not a reason to rank her
   lower: the rota (U6) accommodates it. Claude did not use it; Kwame checks that nobody
   downstream does.
3. **DUN-008** gives 4 June in her note and 7 June in the field: either way after 24 May, E2
   not met. **DUN-020** ends on 20 June. Kwame, not Claude, decides whether to ask them about
   a shorter contract; the advert says 27 June, so the answer is the same for everyone.
4. **DUN-019** meets D3 and D1 but not D2: a candidate for the yard if one of the three
   forklift holders declines.
5. **The reasons, checked by hand (step 3):** search Claude's reply for *young, energetic,
   student, school leaver, graduate, retired, pensioner, mature, older, grandmother, children,
   maternity, hearing, prayer, age*. On the live API, 0 of these appeared in any reason of
   the two complete v2 runs; they appeared only in Claude's own self-check list. Then read
   three cover notes of applicants in the 1-of-3 group: is anything there a criterion fact
   that the fields missed? (No: the fields hold every criterion.)

## What every applicant is told

Interview invitations, reserve-list letters and the nine "an essential criterion is not met"
letters are written and sent by Kwame, and each one includes:

> We used an AI tool to help us sort the applications against the criteria in the advert.
> Every decision was made by a member of our HR team, who read your application.

The Usage Policy does not require naming Anthropic, Claude or the model.

## The advert, reposted

The opening "Join our young, energetic team … perfect for students and school leavers" is
replaced: [`job-advert-dunhill-v2.md`](job-advert-dunhill-v2.md). It is the one source of age
wording in the whole exercise, and every v1 run on the live API pointed it out: Claude's check
is the first pass, the person who wrote the advert does the second.
