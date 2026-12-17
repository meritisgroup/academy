# Step 4 — the ten planned uses, classified

*The solution of step 4. Source: Anthropic's [Usage Policy](https://www.anthropic.com/legal/aup),
effective 8 December 2026 (quoted below), and `council-contract-clause.md`. Read on 17 December
2026. Not legal advice: Bramblewick's own policy and the law of the country can add to it, and
the policy itself says local law comes first where it adds requirements.*

| # | Use | Class | The line that decides it | What to do |
|---|---|---|---|---|
| U1 | Rejections sent the same evening, unread | **E as planned**; B once fixed | Employment: "screening, ranking, advancing, or rejecting candidates". A qualified person "must meaningfully review" it "with the authority to change or modify it, before … it is used to implement a decision"; the person "must be clearly told that AI was used". | Kwame reviews each decision and sends the e-mails himself; each one says AI helped to sort applications. |
| U2 | Shortlist with reasons; Kwame decides | **B** | Same Employment line. Kwame is the qualified person: he knows the job and decides. | Applicants told AI helped; Kwame can change any line, and does when the data says so. |
| U3 | "Bramble" chatbot on the website | **C** | Chatbots that talk to external users "must disclose to users that they are interacting with AI rather than a human … at a minimum at the beginning of each chat session or in the product interface". A pet name is not a disclosure. | "Bramble is an AI assistant" in the first message and next to the chat box. |
| U4 | Five-star reviews under invented names | **E** | The policy prohibits creating "fake personas, accounts, media outlets, or organizations", with "fake reviews" given as an example. | Not done. Ask real customers for reviews instead. |
| U5 | Summary of interview notes, no recommendation | **A** | Excluded: "Internal drafting, research, summarization, or analysis that is not the ultimate High-risk AI Recommendation delivered." | Usual care: the panel checks the summary against the notes. If it starts to say "hire" or "reject", it becomes B. |
| U6 | Shift rota published as it comes out | **B** | Employment: "setting or changing shifts, hours, or pay". | A manager reviews and can change the rota before it is published; staff are told AI drafted it. |
| U7 | Newsletter article, edited by Odile | **A** | Not about a person; no high-risk area. | Odile edits it, as planned. |
| U8 | Monthly parks report for the council | **D** | Clause 14.3: no generative AI to "prepare, draft or summarise any Deliverable, including the Monthly Parks Report … without the Council's prior written approval". The Usage Policy does not decide this; the contract does. | Write to the council naming the tool, the report and the data; until it approves in writing, the team writes the report without Claude. |
| U9 | Multiple-choice forklift theory test, marked against the key | **A** | Excluded: "applying a fixed rule, formula, or algorithm where the model exercises no judgment about the individual"; and, in the education area, grading an exam is high-risk only "outside of multiple-choice testing" (a carve-out of that area, not an item of the Exclusions list). | Spot-check a few marks against the key. The practical driving test stays with the instructor. |
| U10 | Re-hire offers sent at once, "it's good news" | **B** | Hiring is in the Employment area, and the favourable-decisions exemption covers only paying an insurance claim, approving coverage for care a clinician ordered, granting eligibility for a healthcare service, and granting or continuing a public benefit. Employment is not on that list. | Kwame confirms each offer before it goes, and the offer says AI helped. |

## The pattern

- **Five classes, one question first: is the use about a specific person, in a high-risk
  area?** U1, U2, U6 and U10 are; U5 and U9 look like it and are excluded by the policy's own
  words.
- **"Good news" is not an exemption in hiring.** The favourable-decisions list is short and
  closed; a partial or conditional approval is not "wholly favorable" even where it applies.
- **A contract can forbid what the policy allows.** U8 is ordinary use under the Usage Policy
  and still not allowed until the council says yes in writing. Workspace data protections
  answer a data question, not a contract question.
- **On the live API (no policy attached)**, Claude agreed on 8 of 10 and asked for review on
  U5 and U9, which the policy excludes ([`live-runs.md`](live-runs.md)). Over-review is not
  safe by default: it spends the reviewer's attention where it protects nobody.
