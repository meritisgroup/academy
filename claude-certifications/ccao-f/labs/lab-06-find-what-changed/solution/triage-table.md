# Step 1 — the eight tickets, triaged

*The solution of step 1. Each cause comes from an Anthropic help-centre article, read on 17
December 2026; the quoted words are the article's. These are product facts: not verified live
(the API cannot show them). Articles change: when your answer differs, the article you read
today wins.*

**Signing out and starting a new chat fixes none of the eight.** Greta (T1) and Tomasz (T5)
had already tried it. Each ticket has its own change, and three of them are the product
working as designed.

## The table

| # | What changed | Cause | Owner | Next gesture |
|---|---|---|---|---|
| T1 | Ravi enabled the Google Workspace connectors on 24 May | The Bramblewick **Google Workspace** has not yet trusted Claude as an app | Google Workspace admin (IT) | Admin trusts Claude in the Google admin console; everyone waits about 15 minutes, then connects again |
| T2 | Ravi added Stockroom at `…:8443/mcp` on 24 May | Claude connects **from Anthropic's cloud**, on the standard HTTPS port; a custom port and an office-only server cannot be reached | Vendor (Tillbridge), then the Owner (Ravi) | Tillbridge publishes the server on the standard HTTPS port, reachable from Anthropic's IP ranges (an MCP tunnel is an Enterprise-only option, not Bramblewick's); Ravi **removes and re-adds** the connector with the new address |
| T3 | **Who is looking:** an invitee from outside Bramblewick | Expected: for people outside the organisation, the parts of an artifact that use Claude or connectors do not work | Nobody | Tell Kwame no access level changes it. If Hedgerow needs an answer, Kwame asks the tracker and adds the answer as text or a comment |
| T4 | **The device:** Research started on a phone | Expected on mobile: Research searches the web only and skips connectors, with no error | Odile | Start the same Research on the web or in Claude Desktop |
| T5 | **Eleven connectors** on, seven from the directory added for a trial | Most likely cause (the lab's inference: no article links this exact message to connectors): tools and connectors are token-intensive, and eleven may fill the chat before the question. Check by turning connectors off and sending the message again | Tomasz | Turn off the connectors this work does not need; with 10 or more active, set tool access to **On demand** |
| T6 | **Priya's own account-wide Instructions**, set on 24 May, not in the log | "Always answer in bullet points, never in tables" applies to all of her chats and contradicts the project's table rule; only her chats swing | Priya | Scope her Instructions to her own questions, or remove the format line (steps 2 and 3) |
| T7 | **Who created the file:** the centres uploaded the delivery notes | Expected: through the connector, "Claude can change only files it created" | Nobody | Greta moves the twelve notes herself in Drive |
| T8 | **Time:** a week away from the project | Expected: the project's cached content expired, so the first message counted it in full | Nobody | Nothing to fix. Group related questions in one message, especially the first of the day |

## Escalations, with the words on the screen

**T1, to the Google Workspace admin.** "Since Monday 24 May, when the Claude Google Workspace
connectors were enabled, every Bramblewick user who connects Google Drive in Claude gets:
'Claude couldn't finish connecting Google Drive. Try again.' Seven people, from Tuesday 25 May;
signing out and in changes nothing. Claude's help centre says a Google Workspace admin may need
to trust Claude, then about 15 minutes for the policy to propagate."

**T2, to Tillbridge Systems.** "Our Claude connector to `https://stock.bramblewick.example:8443/mcp`
never connects: it says it cannot reach the server, for everyone, since Monday 24 May. Claude
connects from Anthropic's cloud, not from our office, and only on the standard HTTPS port; a URL
with a custom port does not work. Can you make the MCP endpoint reachable on the standard HTTPS
port from Anthropic's IP ranges? Send us the new address: we will
remove the connector and add it again." Ask Tomasz for the exact wording of the message before
it goes: the ticket paraphrases it.

## The sources, sentence by sentence

| # | Article | The sentence that settles it |
|---|---|---|
| T1 | [Use Google Workspace connectors](https://support.claude.com/en/articles/10166901) | Troubleshooting for "Claude couldn't finish connecting Google Drive. Try again.": a Google Workspace admin may need to trust Claude, then "Wait approximately 15 minutes for Google's policy to propagate, then try connecting again." |
| T2 | [Get started with custom connectors using remote MCP](https://support.claude.com/en/articles/11175166) | Connections come from Anthropic's cloud; the server must be "reachable over the public internet from Anthropic's IP ranges", on the standard HTTPS port (a custom port won't work). "If you're hoping to edit a custom connector, you'll need to remove it first, then re-add it using the updated details." |
| T3 | [Share artifacts](https://support.claude.com/en/articles/9547008) | For people invited from outside your organisation: "Parts of the artifact that use Claude or your connectors don't work for them." For link visitors from outside, likewise: "the parts that use connected apps or Claude don't work for them." |
| T4 | [Use research on Claude](https://support.claude.com/en/articles/11088861) | "When you start research in Claude Mobile, Claude only searches the web and doesn't use your connectors." "You won't see an error or other sign that your connectors were skipped." |
| T5 | [How do usage and length limits work?](https://support.claude.com/en/articles/11647753) | "Tools and connectors are token-intensive" … "Turn off apps you've connected when a conversation doesn't need them." |
| T5 | [Use connectors](https://support.claude.com/en/articles/11176164) | "If you have 10 or more connectors active, consider switching to On demand to give your conversations more room." The message itself is in [Troubleshoot Claude error messages](https://support.claude.com/en/articles/12466728), which does not tie it to connectors. |
| T6 | [Use Claude's personalization features](https://support.claude.com/en/articles/10185728) | Account-wide Instructions: "Any instructions you add here will be applied to all of your conversations with Claude." Project instructions "only apply to chats within that project." The article does not say which wins when they conflict: remove the conflict. |
| T7 | [Use Google Workspace connectors](https://support.claude.com/en/articles/10166901) | "Claude can change only files it created": sharing, moving or trashing any other file fails, including files you own. |
| T8 | [Usage limit best practices](https://support.claude.com/en/articles/9797557) | "Caches expire after a period of inactivity." "If you come back to a project after a long break, your first message counts that content in full again." |

## Why each "what changed" matters

- **A setting** (T1, T2): the change log has it. The fix is with whoever owns the other end.
- **A personal setting** (T6): the log does not have it. Account-wide Instructions are yours
  alone; the clue is that only one person's chats change. Ask the person what they changed.
- **A device, a viewer, a file's creator, time away** (T4, T3, T7, T8): nothing was configured
  at all. The person did something different from the day it worked, and the product behaves
  as its article says.
- **A number** (T5): eleven connectors where three were needed.

## What Ravi tells the pilot group

> Eight tickets this week, eight different causes, so no "sign out and start again". Two need a
> fix from others: Google Drive (our Google admin trusts Claude, then wait 15 minutes) and
> Stockroom (Tillbridge moves it to the standard HTTPS port; I re-add it). Three are how Claude
> works: outsiders can't use the Claude parts of a shared artifact, Research on a phone skips
> your connectors (start it on the web or desktop), and Claude can only move Drive files it
> created. Two tips for everyone: turn off connectors a chat doesn't need, and put related
> questions in one message. When something breaks, send me the exact words on the screen and
> what you did differently from the last time it worked.
