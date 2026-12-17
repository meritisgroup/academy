# The triage prompt — v2

*The solution of step 1, as a prompt: attach `tickets.md` (with Ravi's change log) to a new chat
and paste it. Claude's table is a first draft: you check each cause against the help-centre
article named in [`triage-table.md`](triage-table.md) before anything is sent.*

```text
Attached: the eight open support tickets of our Claude Team pilot, with the change log of the month. Ravi, the IT administrator and workspace Owner, wants to send everyone "sign out, sign in, start a new chat" and close them all. Do not write that message.

For each ticket, give:
1. What changed just before the problem started: a line of the change log, or what the person did differently (device, feature, number of connectors, who is looking). Say "nothing found" if nothing did.
2. The likely cause, in one sentence.
3. Who owns the fix: the person who raised it, the workspace Owner, the Google Workspace admin, the vendor who runs a server, or nobody (the product works as designed).
4. The next gesture, in one sentence.
5. For anything escalated: the symptom and the exact error text to pass on, copied from the ticket.

When you are not sure how a claude.ai feature behaves, write "check the help centre" instead of guessing. Then say which tickets signing out and starting a new chat would fix.
```

## What changed, and why

| v1 (Ravi's) | v2 | Why |
|---|---|---|
| "Write the message I send to everyone so that I can close them all" | One row per ticket: what changed, cause, owner, gesture | One message for eight tickets assumes one cause. Each ticket has its own, and most are not the person's to fix. |
| Nothing about the change log | "What changed just before" first | The cause is usually the last change: a setting, a device, a new viewer, a new line of instructions. |
| Nothing about owners | Five owners, one of them "nobody" | Three of the eight are the product working as designed: closing them needs an explanation, not a fix. |
| Nothing about escalation | The exact error, copied | The person who owns a server or a Google setting needs the words on the screen, not "it doesn't work". |
| — | "Check the help centre" allowed | A triage that guesses how a feature behaves is worse than one that says it does not know. |
