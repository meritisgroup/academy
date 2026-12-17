# Step 4 — two usage levers for the helpdesk

*The solution of step 4: the note Priya sends to the 14 people of the Plant Doctor helpdesk
before the busy weeks of June. Each lever comes from a help-centre article, read on 17 December
2026 (not verified live: usage limits are a claude.ai product fact).*

> **Getting more out of our Claude limits in June**
>
> 1. **Routine replies at a lower effort.** For the usual care and returns e-mails, choose
>    **Low** or **Medium** effort in the model menu. Keep a higher effort for the rare hard
>    e-mail with several problems in it. (Lab 3 measured it: the hard e-mail was fully answered
>    at Low and at High, at about a third of the output.)
> 2. **One message, several e-mails.** When three e-mails ask the same kind of question, paste
>    them in one message and ask for three drafts, each under the customer's name.
> 3. **Connectors off when the chat does not need them.** The helpdesk project needs none: our
>    guides and the policy are in its knowledge.
>
> A first message after a few days away costs more: the project is read in full again. That
> is normal, not a fault.

## Why these, and not others

| Lever | Source | What it does not do |
|---|---|---|
| Lower effort for routine work | [How do usage and length limits work?](https://support.claude.com/en/articles/11647753): "Choose a lower effort level for routine tasks that don't need Claude's most thorough responses." "Higher effort uses more tokens." | It does not change the model: effort and model are two settings. |
| Group related questions | [Usage limit best practices](https://support.claude.com/en/articles/9797557): "If you have multiple related tasks or questions, group them in a single message." | Grouping unrelated e-mails makes the reply harder to check; keep it to one kind of question. |
| Connectors off | [How do usage and length limits work?](https://support.claude.com/en/articles/11647753): "Tools and connectors are token-intensive." | A new chat does not help: connectors are an account setting, so it loads the same ones (our reasoning, not an article's; T5). |
| First message after a break | [Usage limit best practices](https://support.claude.com/en/articles/9797557): "Caches expire after a period of inactivity." | Nothing to fix (T8). |

**Two levers that look right and are not.** "Start a new chat for every e-mail to keep chats
short" is already the rule in the project (one chat per e-mail); it does not reduce what each
chat loads. "Switch everyone to the cheapest model" is a model choice, decided per task in lab 3,
not a usage fix.
