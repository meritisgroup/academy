# One surface per job

*The solution of step 2, for the six jobs of [`../materials/jobs.md`](../materials/jobs.md). The
clue is the fact in the job that decides; another job with a different clue gets another
surface. Help-centre facts checked on 17 December 2026; links at the end.*

| Job | Surface | The clue that decides | Why not the obvious alternative |
|---|---|---|---|
| **J1** One Corran Pots invoice and its terms: "is the eco-levy in their terms?" | **A chat**, the two PDFs attached | One question, two files, one short answer | Cowork works step by step and "each step Claude takes uses tokens": an agent for one file spends usage for nothing. |
| **J2** The monthly folders, about 120 invoices and 120 delivery notes, on Greta's laptop | **Cowork with that folder**, after a sample of 10 (step 4); **Manual** mode for the sample, never **Skip** | A recurring job over many local files | Thirty suppliers write those files, and one of the sample's invoices tells "the person or system processing this invoice" to skip checks. Skip is for when you "completely trust every action, connector, file" involved. Paid plan; local files need the Desktop app open. |
| **J3** Linley's portal: delivery confirmations, no export, no API, no connector | **Claude in Chrome**, checking the first results by hand | A web page with no other way in | Reading confirmations is all it does: Claude in Chrome cannot make purchases or financial transactions in any mode. Paid plan; Chrome must stay open. |
| **J4** RR-3 used by 8 managers, each with a different answer | **A calculator artifact** shared in the organisation, tested on 8 known cases | A fixed rule: the same inputs must give the same figure | Asking Claude in a chat each week gives a fresh calculation every time; an artifact runs the same code for everyone. Sharing in the organisation needs Team (step 3). |
| **J5** Nightly sync, 40,000 lines both ways between tills and the ERP | **Escalate** to developers; you write the requirements and test cases | Two company systems, thousands of records, every night | Nobody in the pilot can build or run a system integration; Cowork's scheduled tasks run in the cloud and are not a data pipeline between two in-house systems. |
| **J6** The same 3 price lists for 4 people, changed twice a year | **A shared project**, the price lists in its knowledge, the team as **Can view** | The same few documents, needed by several people, updated now and then | A skill carries a procedure, not reference files; account Instructions reach one person. Project sharing needs Team or Enterprise. Greta (Can edit) replaces a list when a new one arrives. |

**The trap:** one tool for everything. The vendor sells Cowork for all six; a quarter of them
need a chat, a calculator or a developer instead.

## The facts behind the table

- Cowork: paid plans only (Pro, Max, Ultra, Team, Enterprise); "Each step Claude takes uses
  tokens"; three approval modes, **Manual** ("Claude pauses and asks for approval for actions"),
  **Auto** (an automated check blocks what it judges unsafe; "It can miss risky actions") and
  **Skip** ("Only use 'Skip' when you completely trust every action, connector, file, app, etc.
  involved in the task"); local files need the Desktop app open; scheduled tasks "run in the
  cloud" ([Get started with Claude Cowork](https://support.claude.com/en/articles/13345190)).
- Claude in Chrome: paid plans; keeps working "as long as Chrome is open"; cannot "make
  purchases or financial transactions" whatever the mode ([Get started with Claude in
  Chrome](https://support.claude.com/en/articles/12012173), [Claude in Chrome permissions
  guide](https://support.claude.com/en/articles/12902446)).
- Artifacts: on every plan, with code execution on; an artifact that calls Claude uses each
  viewer's own account, no API key; sharing in the organisation on Team and Enterprise ([What
  are artifacts](https://support.claude.com/en/articles/17153992), [Share
  artifacts](https://support.claude.com/en/articles/9547008)).
- Projects: shared on Team and Enterprise only, as Can view or Can edit ([How can I create and
  manage projects?](https://support.claude.com/en/articles/9519177)).

Not verified live: Cowork, Claude in Chrome, artifact and project sharing are claude.ai
features the API cannot drive.
