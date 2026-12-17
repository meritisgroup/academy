# Model and effort per task

*The solution of step 3. The model menu next to the send button sets the model and the effort
level for the chat ([help centre: Change the model, effort, and thinking
settings](https://support.claude.com/en/articles/8664678-change-the-model-effort-and-thinking-settings), checked 17 December 2026). Which
models you see depends on your plan: Fable models, for example, are not on Free.*

| Task | Choice | Why, in one line |
|---|---|---|
| Routine Plant Doctor drafts: one or two questions the guides cover (R1 to R5), about 1,100 a month in spring, a person reads each one | **Sonnet 5.5 or Haiku 5.5 at Low or Medium effort** | High volume, short answers from the project's own files, a reviewer on every draft: the help centre says "Low and Medium work well for routine tasks and stretch your usage further". |
| The rare hard e-mail: several questions that touch different guides, a safety point and a refund (H1) | **Start at the default effort; raise it, or move to Opus 5.5, only if a test on a few such e-mails shows it misses a point** | "For complex tasks, raise the effort level"; but the live test below found Low already covered all four points of H1, at a third of the output. Raise effort when a test shows a need, not by default. |
| Odile's newsletter item with the brand-voice skill | **The default model and effort** | A short piece of writing: "Simple questions, basic information requests, and general writing don't need extra effort." |

**What the live API showed on H1** (Haiku 5.5, two runs per level): at **Low**, both replies
covered the four points (blight steps from CG-02; "our guides don't cover" greenhouse watering,
with the hand-over; the pet question handed over, vet first if eaten; seeds not guaranteed unless
faulty) in about **2,100 output tokens**. At **High**, both covered the same four points in about
**6,000 output tokens**, nearly three times as many; one put the vet advice first, the most
urgent point. Higher effort "uses more tokens" and reaches your usage limit faster: on this
request it bought ordering, not content.

**The trap:** the top model at the highest effort "to be safe" for every e-mail. It spends the
team's usage on 1,100 routine drafts a month that a lighter setting answers just as well, and
the reviewer still reads every one.
