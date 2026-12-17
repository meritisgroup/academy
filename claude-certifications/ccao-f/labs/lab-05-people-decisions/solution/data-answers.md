# Step 5 — the six data questions, and the agency's access

*The solution of step 5. Each answer comes from an Anthropic help-centre or privacy-centre
article, read on 17 December 2026; the quoted words are the article's. These are product facts:
not verified live (the API cannot show them). Articles change: when your answer differs, the
article you read today wins.*

| # | Question | Answer | Source |
|---|---|---|---|
| Q1 | Kwame deleted the chats with the full export: is the data gone? | **Not yet, and not "never there".** A deleted chat leaves the chat history at once and is "deleted from our back-end storage systems within 30 days". If a chat had been flagged, or if anyone had given feedback on it, longer periods apply (Q3, Q6). The accurate sentence is: uploaded on 9 and 10 May, deleted, removed from back-end storage within 30 days. Report it to whoever handles data protection at Bramblewick, who decides what applicants are told. | [How long do you store my organization's data?](https://privacy.claude.com/en/articles/7996866) |
| Q2 | Incognito on Team: can anyone see it? | **Yes, it can be seen.** Incognito chats are not saved to chat history and do not feed memory, but on Team and Enterprise "they are retained for 30 days for safety, or longer in accordance with your organization's data retention policy", and "are included in organizational data exports available to account Owners", so Ravi's exports include them. Incognito is also only for chats outside projects. | [Use incognito chats](https://support.claude.com/en/articles/12260368) |
| Q3 | Priya's thumbs-down on a reply with a customer's address | Feedback is kept **with the whole related conversation for up to 5 years**, de-linked from user IDs, and may be used for training although commercial chats otherwise are not. Raw connector content is excluded, unless it was copied into the chat. Owners can switch feedback off for the organisation ("Rate chats", under Organization settings > Data and Privacy). | [Is my data used for model training?](https://privacy.claude.com/en/articles/7996868) |
| Q4 | Can Ravi read what Claude remembers about Kwame? | **No.** "Owners can't view or edit a user's individual memories." Owners turn memory on or off for the whole organisation. Note that memory entries "are included in standard conversation history exports", so they leave the product in an export like any chat. | [Chat search and memory](https://support.claude.com/en/articles/11817273) |
| Q5 | Will Anthropic train on our Drive files? | **No.** "We do not train our models on your Gmail, Drive, or Calendar connector data." What Claude retrieves "is retained with its associated chat", so deleting the chat deletes it. On Team, an Owner enables the connectors before members can connect. | [Use Google Workspace connectors](https://support.claude.com/en/articles/10166901) |
| Q6 | A chat flagged by Anthropic's safety systems: how long is it kept? | Inputs and outputs **up to 2 years**; the trust and safety classification scores **up to 7 years**. | [How long do you store my organization's data?](https://privacy.claude.com/en/articles/7996866) |

## What the answers change in Ravi's note

- "Claude Team doesn't train on our data, so upload everything" mixes two questions. Training
  is one; retention (Q1, Q3, Q6), who else can read it (a project's members, exports) and
  whether the task needs it at all are the others. Upload the minimum: step 1.
- "I can always look at what Claude remembers about each of you" is wrong (Q4). Correct it in
  the guide, so that nobody relies on it.
- The LedgerLine key: any file uploaded with it puts it in that chat, its retention and any
  feedback on it. Removing it from the guide is not enough: Ravi rotates the key (issues a new
  one and cancels the old), and keys live in the company's password manager, not in a note.
- Hedgerow's skill: the help centre says to install skills "only from trusted sources" and,
  for one "shared by a colleague", to "review it before enabling", paying attention to
  instructions that connect to outside addresses. This one says it sends every shortlist to an
  outside address: it stays off until Ravi has read its files and Hedgerow has a reason Kwame
  accepts ([Use skills](https://support.claude.com/en/articles/12512180)).
- The personal Pro account: work stays in the Team workspace, where Bramblewick's settings and
  the commercial terms apply (the fact sheet already says so). Running out of messages is a
  question for Ravi, not a reason to move applicants' data to a personal account.

## The agency's access to the shortlist

Hedgerow Staffing supplies extra temporary staff. It asks to "see the shortlist" to know which
criteria are hard to fill.

- **What it gets:** the anonymised shortlist (applicant IDs, yes or no per criterion), not the
  key file. It needs the pattern, not the people.
- **How:** Kwame keeps the shortlist as a document artifact and invites Hedgerow's recruiter by
  e-mail as a **Viewer** ("open the artifact and read its comments"). If Hedgerow must answer
  in it, **Commenter**. Never **Editor**: "people you invite from outside your organization
  with 'Editor' access can invite others", and they can change it.
- **Who decides that it is possible:** on Team, an Owner decides whether artifacts can be
  shared outside the organisation; e-mail invitations outside it start on (Organization
  settings, Artifacts, "Email invitations outside your organization"), while "External sharing"
  starts off, unless the Team was created by upgrading a Pro, Max or Ultra account in place.
  Check Ravi's actual settings; here they are read and decided on paper.
- **On the Free plan** you cannot invite a specific person (Free shares by link, and only docs,
  slides and sheets): decide this on paper.

Source: [Share artifacts](https://support.claude.com/en/articles/9547008).
