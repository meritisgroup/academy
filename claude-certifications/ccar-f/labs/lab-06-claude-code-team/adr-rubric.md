# ADR-006 self-check

Read your ADR once against each line. Answer yes or no; a "sort of" is a no. Nothing here is graded: the rubric
tells you what a reader who was not there needs.

| # | Criterion | Yes / no |
|---|---|---|
| 1 | The context has what happened, with numbers and the Claude Code version: the edit made despite `CLAUDE.md`, the exit codes of the typo (2) and of the crash (1), the deploy Claude started, the review that said "Not LGTM" and exited 0. | |
| 2 | Each kind of instruction is placed by who it must reach (one person, the team, test files only, CI) and by whether the model may ignore it. | |
| 3 | Each rule with zero exceptions names both layers: the permission rule and what the hook adds that the pattern cannot express. | |
| 4 | It says what happens when the guard itself fails (exit 1, a timeout, input it cannot read), and why. | |
| 5 | The Stop hook's loop breaker is stated: what Claude sees the first time, what the person sees the second. | |
| 6 | The CI line is given flag by flag, with what makes the job red, including a review that did not happen. | |
| 7 | The credential has a home that is neither the repository nor a shell history, and an owner who rotates it. | |
| 8 | "How we will know it was wrong" names signals that can be counted, with a threshold and a date. | |

## A good paragraph

This is what criterion 3 looks like when it is met:

> **Generated files.** Claude Code refuses `Edit` and `Write` under `kestrel/generated/` through the deny rule
> `Edit(/kestrel/generated/**)` (a `Write(...)` rule matches nothing). The rule does not see `python -c
> "open('kestrel/generated/schemas.py', 'a')"` or `cd kestrel && echo x > generated/schemas.py`, so
> `hooks/guard.py` blocks any command line that names the folder and can write, and any spelling of the path. The
> hook is registered with `onFailure: "block"`: if it crashes, the call is refused.

What makes it good: it names the two layers, gives one case the first layer misses, and says what happens when the
second one fails.
