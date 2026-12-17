# Lab 6 rubric — score yourself

Score each criterion **0** (not done), **1** (partly) or **2** (done), from your triage, your
format log and your notes. 8 or more out of 10, with no 0: you have the skill. Then compare
with [`solution/`](solution/).

| # | Criterion | 2 = done when you can point to… |
|---|---|---|
| 1 | **Each ticket has what changed, a cause, an owner and a gesture** | Eight rows; each cause matched to a help-centre article and its sentence; three tickets (T3, T7, T8) closed as "nobody: works as designed" with the explanation the person gets; "sign out and start a new chat" fixes none of them, and you said so. |
| 2 | **Escalations carry the symptom and the exact error** | T1 to the Google Workspace admin with "Claude couldn't finish connecting Google Drive. Try again.", the date it started and how many people; T2 to Tillbridge with the address, the port, "Claude connects from Anthropic's cloud on the standard HTTPS port", and the remove-and-re-add that follows (no MCP tunnel: that is Enterprise only). |
| 3 | **The conflict found in the right layer** | T6 traced to Priya's account-wide Instructions (not in the log), with the clue that only her chats swing; your format log shows the swing reproduced (rows 1 to 7) before any change. |
| 4 | **One change, then the same requests again** | One layer changed (Priya's Instructions scoped or her format line removed), the project instructions untouched, R1 to R5 rerun in new chats with rows 8 to 14 filled, and your own Instructions put back. |
| 5 | **Usage tickets get the lever that fits** | T5: unused connectors off, On demand (the Auto alternative, suggested with 10 or more), the cause labelled most likely, with the retest; T8: cache expiry explained, nothing to fix; a note to the helpdesk with lower effort for routine replies and related e-mails grouped, each with its article. |

Score 1, typically: causes right but no article, or T3 "give her more rights" (1); "Drive
doesn't work, please check" without the error text, or T2 sent to Ravi alone (2); the 17 May
project rule made stricter, or the swing "fixed" without being reproduced first (3); two changes
at once, or a retest on different requests (4); "start a new chat" for T5, or "use a cheaper
model" as the usage fix (5).

## A worked good output

The full answers are in [`solution/`](solution/). Three lines, for a quick check:

> **T6.** "What changed: Priya's own account-wide Instructions on 24 May ('always bullet points,
> never tables'), not in the log. Cause: they reach all her chats and contradict the project's
> table rule; colleagues have no swing. Owner: Priya. Gesture: scope them to her own questions;
> retest R1 to R5."

> **T3.** "What changed: the viewer, an invitee from outside Bramblewick. Cause: expected; for
> outsiders, 'parts of the artifact that use Claude or your connectors don't work'. Owner:
> nobody. Gesture: tell Kwame no access level changes it."

> **T1 escalation.** "Since 24 May, every user connecting Google Drive gets 'Claude couldn't
> finish connecting Google Drive. Try again.' Seven people. Please trust Claude in the Google
> admin console; we will wait 15 minutes and retry."

**Why it scores 2.** Each line starts from what changed, names who can act, and takes the
product fact from the article, not from what seems likely.

**For contrast, Ravi's Friday plan scores 0 on criteria 1, 2 and 5:** one message for eight
tickets, no error passed to anyone who could fix it, and "start a new chat" for a length limit
that every new chat loads again.
