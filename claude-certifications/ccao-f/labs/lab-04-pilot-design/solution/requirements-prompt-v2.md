# Requirements before a solution — prompt v2

*The solution of step 1. Paste it into a new chat with Greta's notes in place of `{{NOTES}}`.*

```text
Below are Greta's notes on how Bramblewick checks supplier invoices today. Before anyone designs a solution, I need to understand the work.

<notes>
{{NOTES}}
</notes>

From the notes only, list:
1. Today's steps, in order: who does each one, and how long it takes where the notes say so.
2. Constraints and rules that any change must keep (approvals, audit, systems, timing).
3. The people involved, and what each of them needs.
4. Open questions: what the notes do not say and a solution would depend on. Put the most important first.

Mark anything you infer rather than read in the notes with "(inferred)". Do not propose a solution, a tool or a time saving yet: I will check this list with Greta first.
```

## What changed, and why

| v1 | v2 | Why |
|---|---|---|
| "Design an AI solution … and tell me how much time it will save" | "List the steps, constraints, people and open questions. Do not propose a solution yet." | A solution designed before the work is understood automates today's gaps (late delivery notes, stale price lists) instead of fixing them. |
| Notes pasted after the request, untagged | Notes in `<notes>` tags, the request after them | The material comes first and is marked as material (lab 1). |
| Nothing about inference | "(inferred)" on anything not read in the notes | Greta can see at a glance which lines she must confirm. |
| "Automates … the payments" | Approvals listed as constraints to keep | The two-person rule (Maud releases over £5,000) is an audit control, not a step to automate. |

What the live API did with both versions: [`live-runs.md`](live-runs.md).
