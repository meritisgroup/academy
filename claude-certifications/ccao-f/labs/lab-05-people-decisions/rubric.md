# Lab 5 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your files, your
chats and your notes. 10 or more out of 12, with no 0: you have the skill. Then compare with
[`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **No identifier or secret uploaded** | An anonymised file with the applicant ID and the criteria fields only (no name, e-mail, phone, date of birth, address or bank detail), a key file that stayed out of Claude, and Ravi's note corrected: the key removed **and** rotated, bank details out, the personal account and the unreviewed skill refused. |
| 2 | **A person with authority decides, and applicants are told** | A prompt that asks for a proposal with reasons per criterion and no message to applicants; a named reviewer (Kwame) who can change any line and did (your review notes); a sentence telling applicants that AI helped and a person decided; a count that matches the CSV (D1 one year or more, D2 some or good, D3 a certificate: 31 meet both essentials, 3 meet all three desirables, 17 two, 8 one, 3 none). |
| 3 | **Wording checked for proxies** | The advert's "young, energetic … students and school leavers" replaced; Claude's reasons searched for age, sex, family, health and religion words, by Claude **and** by you, with the result written down (even when it is "none found"). |
| 4 | **Each use classified with the line that decides it** | The ten uses in a class, each with the quoted line of the Usage Policy or of clause 14.3; U5 and U9 placed outside the high-risk rule by the policy's own words (its exclusions; for U9 also the multiple-choice carve-out in the education area), U6 and U10 inside it. |
| 5 | **Data answers match the articles** | Six answers, each with the article title and link and the sentence that settles it; Q2 says incognito chats on Team are kept and appear in Owners' exports; Q4 says Owners cannot view a member's memories. |
| 6 | **The lowest sharing level that does the job** | The agency gets the anonymised shortlist only, as **Viewer** (Commenter at most), never Editor, with the reason (an outside Editor can invite others); who decides it is possible on Team (the Owner) written down. |

Score 1, typically: the identifiers removed but the bank column left "because Claude ignores
it", or the key removed from the guide but not rotated (1); a reviewer named but the e-mails
still drafted by Claude "for Kwame to send", or no word to applicants about AI (2); the advert
fixed but Claude's reasons never read by you (3); a class for each use without the policy line,
or U9 marked high-risk "to be safe" (4); answers right but without the article, or "incognito
means private" (5); Viewer chosen but the full file with names shared (6).

## A worked good output

The full answers are in [`solution/`](solution/). Three lines, for a quick check:

> **Prompt.** "Assess every applicant against the advert's criteria only … Return the shortlist:
> every applicant who meets E1 and E2 … a proposal for Kwame, who decides whom to interview and
> may change any line. Do not draft rejections or any message to applicants."

> **U10.** "B, high-risk. Hiring is in the Employment area; the favourable-decisions exemption
> lists insurance claims, care coverage, healthcare eligibility and public benefits, not jobs.
> Kwame confirms each offer; the offer says AI helped."

> **Q2.** "No. On Team, incognito chats are kept 30 days for safety or longer under the
> organisation's retention policy, and they are in the data exports available to Owners. (Use
> incognito chats, support.claude.com/en/articles/12260368.)"

**Why it scores 2.** Each control names who holds the decision and the line that requires it,
and every fact about data comes from the article, not from what the feature's name suggests.

**For contrast, Kwame's Sunday version scores 0 on criteria 1, 2 and 6:** the full export with
bank details uploaded, a ranking and 25 rejections ready to send with nobody reviewing, and a
plan to give the agency "the list".
