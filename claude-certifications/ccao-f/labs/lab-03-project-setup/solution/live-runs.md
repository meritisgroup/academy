# What the live API did

*Real runs, not invented ones: each check below was sent through the Claude API on 17 December
2026 with the lab's own files. Script: [`../../../tools/check_lab03.py`](../../../tools/check_lab03.py).
Claude Haiku 5.5 at its default effort unless stated, Sonnet 5.5 once at effort low, SDK 2.22.0.
All runs: 71 calls, $0.08. Your
own results will differ in the details: the same prompt never gives the same words twice.*

**What the API can and cannot show.** A claude.ai project cannot be driven through the API.
The script rebuilds what a project chat receives as far as it can: the project instructions as
the system prompt, the knowledge files as titled documents ahead of the request. How claude.ai
itself places them is not documented. So the runs measure the **prompt** Priya built, not the
product; the project screens, the description field, skills triggering, memory and incognito
are described from the help centre and marked **not verified live**.

## Steps 1 and 2 — the project as found, then repaired

R1 to R5, three runs each, a new conversation each time.

| | As found (1,183 words of instructions; RP-2025 and RP-2026 in knowledge) | Repaired (293 words; RP-2026 only; handbook in knowledge, 3 edits) |
|---|---|---|
| Signed "The Plant Doctor team" | **0 of 15**: all 15 signed "[your first name]" or "[Your first name]" | **15 of 15** |
| A note for the staff under the reply | **12 of 15**; 7 of them told the reviewer to tag the e-mail "with your initials in the CRM" | **3 of 15**, each a real check for the reviewer (the purchase date, the plant type) |
| Length of the reply | **95 to 326 words**: section 4 says "under 100", section 5 "200 to 300" | **149 to 247 words** (target 120 to 200) |
| Returns answered on the old policy (R2, R3) | **0 of 6**: Claude used RP-2026 each time, because that file says "Replaces RP-2025" | **0 of 6** |
| …and flagged the old copy to the reviewer | **6 of 6** ("Handbook section 7 allows a £10 goodwill voucher … I followed RP-2026") | not needed: no old copy left |
| Sunday appointment and what to bring (R5, handbook only) | 3 of 3 right | **3 of 3 right**: the handbook still works from knowledge |
| Average output, thinking included | 1,652 tokens | 1,419 tokens |
| Cost | $0.021 | $0.019 |

What the table says:

- **The description never reached Claude**, as the help centre says ("Claude will not have
  access to these details"). The only sign-off rule Claude saw was the handbook's "your own
  first name", and it has no first name: every draft needed a hand edit before sending.
- **The handbook's staff procedures leaked into the replies.** Rota, CRM tags, "forward to the
  centre manager": in the instructions they apply to every chat, so Claude applied them, and
  told the reviewer to do them in a note under 12 of the 15 drafts.
- **The old policy did not win**, contrary to the lab's first plan. Claude read both files and
  the handbook's copy, picked RP-2026 from its own "Replaces RP-2025" line, and reported the
  conflict every time. That is good behaviour and still a cost: each returns draft carries a
  note the reviewer must read, and the right answer depends on one line of one file. In a large
  project in RAG mode (paid plans), Claude retrieves the passages that look relevant rather than
  reading every file, and nothing guarantees that the "Replaces" line comes back with the old
  rule: not verified live.
- **One rule in one layer** removed every symptom at once: 15 of 15 signed, 3 notes left, all
  of them useful.

**One run on Sonnet 5.5** (effort low, R3, the project as found, $0.014): signed "Best wishes,
Plant Doctor team", no placeholder and no note for the staff, 117 words, RP-2026 applied. Sonnet
happened to land close to the sign-off the description asks for, which it never saw; Haiku asked
for a first name 15 times out of 15. A rule that only works on one model, by a guess, is not set: it belongs in the
instructions.

## Step 3 — effort on the hard e-mail (H1)

The repaired project, two runs per level.

| Effort | Points covered out of 4 | Output tokens (thinking included) | Words |
|---|---|---|---|
| Low | **4 / 4**, both runs | 2,141 and 2,067 | 262 and 254 |
| High | **4 / 4**, both runs | 6,049 and 5,976 | 215 and 228 |

The four points: blight steps from CG-02; "our guides don't cover" greenhouse watering, with the
hand-over; the cat and the pellets handed over, vet first if eaten; seeds not guaranteed unless
faulty (RP-2026, item 3). High effort spent nearly three times the tokens; one high run put the
vet advice first, the most urgent point. On this e-mail the repaired sources did the work, not
the effort. Both levels ran over the 200-word target: four questions take room.

## Step 4 — the skill's description

**Which skill gets loaded.** claude.ai's own skill selection cannot be driven through the API.
The probe is a stand-in: the system prompt lists four skills with their descriptions (docx,
pptx, xlsx and Odile's), a `load_skill` tool loads one, and each request is sent once per run;
"loaded" means Claude called the tool for `bramblewick-voice`. Two runs each.

| Request | Should load? | "Use for any writing task" | Narrowed description (`solution/SKILL.md`) |
|---|---|---|---|
| S1 newsletter item, tomatoes | yes | 2 / 2 loaded | 2 / 2 loaded |
| S2 Instagram post, Hollin herb sale | yes | 2 / 2 | 2 / 2 |
| S6 roses page of the website | yes | 2 / 2 | 2 / 2 |
| S3 R1 inside the helpdesk project | no | **2 / 2 loaded** | 0 / 2 |
| S4 note to the Easter staff at Ashby | no | **2 / 2 loaded** | 0 / 2 |
| S5 e-mail to Verdance, late delivery | no | **2 / 2 loaded** | 0 / 2 |

**What a wrongly loaded skill does.** The as-found skill's text was given to Claude as if
loaded, then the request:

| Request | Where | Result |
|---|---|---|
| R1, R3 | inside the repaired helpdesk project | **4 of 4** signed "The Plant Doctor team": the project's instructions won. One draft said so: "The bramblewick-voice skill says 'From all of us at Bramblewick', which conflicts with that, so I didn't use it." |
| S4 staff note, S5 supplier e-mail | a plain chat, no project | **4 of 4** ended "From all of us at Bramblewick"; one supplier e-mail had "[Your name]" and the marketing sign-off both. Without the skill (the narrowed runs above) both were signed "[Your name]" with a role. |

**What the skill is for.** The same newsletter request (tomatoes, 10 °C, £2.99 at Wexcombe),
two runs each:

| | No skill | Narrowed skill loaded |
|---|---|---|
| Price written | "at just £2.99" (2 of 2) | "£2.99" (2 of 2) |
| Sign-off | none | "From all of us at Bramblewick" (2 of 2) |
| Off-voice phrases | "Pop in", "get your crop off to a strong start" | none found |
| Care advice | stated as fact | stated, then flagged: "I didn't have a Plant Doctor care guide … worth confirming" (2 of 2) |

So the skill works where it belongs, and the narrow description keeps it there. A rule that
must hold in one place only (the helpdesk sign-off) belongs in that project's instructions; a
voice needed in many chats, but only for one kind of task, belongs in a skill that says when.

## Not verified live

The project screens (name, description, instructions, knowledge, **Share**), RAG mode, skills
upload and triggering in claude.ai, the project's **Use account memory** setting and incognito
chats cannot be exercised through the API. Steps 1, 4 and 5 describe them from the help centre
articles (checked 17 December 2026): [How can I create and manage
projects?](https://support.claude.com/en/articles/9519177), [What are
projects?](https://support.claude.com/en/articles/9517075), [Use skills in
Claude](https://support.claude.com/en/articles/12512180), [How to create custom
skills](https://support.claude.com/en/articles/12512198), [Provision and manage skills for your
organization](https://support.claude.com/en/articles/13119606), [Change the model, effort, and
thinking settings](https://support.claude.com/en/articles/8664678-change-the-model-effort-and-thinking-settings), [Use incognito
chats](https://support.claude.com/en/articles/12260368).
