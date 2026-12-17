# ADR-001 — Where the booking rules live, and what runs the loop

- **Status:** accepted
- **Date:** 2026-12-29
- **Decider:** Priya Raman, head of digital, Kestrel Housing
- **Author:** Meritis architect

## Context

In the first day of the pilot (27 and 28 December), Kestrel Repairs booked Brightfix Plumbing to 14 Larch
Court for a caller who could not be verified (R-2002, no date of birth), and booked Amara Lindqvist's roof with
scaffolding quoted at **£2,400**, above the assistant's delegated limit of **£1,500** per job (R-2004). Both rules
were in the system prompt. The loop also failed three ways of its own: it answered only the first of two tool
calls (R-2008, HTTP 400), it stopped on the word "done" in the model's text, and it logged a run that hit its
25-call cap as a success.

The rules that must hold on every request:

1. No `book_contractor` until `verify_tenant` returned `verified` for the same tenant id in this conversation.
2. No booking with an estimate above £1,500; such a job goes to the repairs desk.

Volume: about **1,100 requests a month**. Measured on the live API (the lab was checked on 17 December 2026) with the new loop on Claude Sonnet 5.5
(effort low): R-2001 was booked in **3 model calls for $0.017** (verification and contractor search in parallel in
the first call); four pilot requests averaged **$0.017** and 2 to 4 calls, so about **$19 a month** at pilot volume (1,100 x $0.017).

## Options considered

**Where the rules live.**

- *System prompt only.* It was there on Sunday and R-2002 and R-2004 were booked anyway. It makes a violation
  less likely, not impossible, and nothing records when it fails. It stays, as guidance: it keeps denied calls
  rare and replies sensible. It guarantees nothing.
- *A gate in the application* (`kestrel/gate.py`), called before every tool runs. Deterministic, tested offline
  (94 tests, adversarial ids, estimates and slots), and it fails closed: an unknown tool or an input it cannot read is
  denied. The denial goes back to the model as an `is_error` tool result that says what to do instead. Cost: it
  must follow every new tool, and someone must own it.
- *An Agent SDK `PreToolUse` hook.* The same check, registered as a callback. It would hold as well, but by default
  a hook that raises does not block: the call goes on to the normal permission flow, where it may still be asked
  or denied but the guard no longer applies, unless the matcher sets `on_failure="block"`, and it comes with the
  SDK's agent harness, which this assistant does not need.
- *A Claude Code hook.* Guards a developer's agent in a repository; the assistant is a tenant-facing chat. Out of
  scope (it is the tool for lab 6).

**What runs the loop.**

- *Messages API, own loop.* About 60 lines; the gate is one function call; every request and result is visible to
  our tests. We own `stop_reason` handling and the turn cap.
- *Claude Agent SDK.* Loop, hooks and sessions are given, but its strengths (file and shell tools, subagents,
  Claude Code settings) are not needed for four business tools, and our gate would move into a hook.
- *Claude Managed Agents.* The loop and the session state run on Anthropic's side. Our four tools would be custom
  tools that our application still executes, so the gate stays ours anyway; we would add an event stream to
  operate for a pilot of 1,100 requests a month.

## Decision

The booking rules are enforced by `Gate.check` in the application, before every tool call, and the prompt keeps
them as guidance only. The loop runs on the Messages API, ends on `stop_reason` (`end_turn`), treats `max_turns`
(8) as a safety net that escalates, and answers every tool call of a turn in one user message.

## Consequences

- A booking without verification, or above £1,500, cannot happen through the assistant, whatever the model writes;
  an over-limit job reaches the desk even if the model ignores the redirect.
- Every new tool needs a line in the gate, or the gate denies it (`unknown_tool`): safe, and visible in tests.
- The estimate is the model's own figure. The gate trusts the number it is given; a model that lowers its estimate
  after a denial is not caught here. Accepted for the pilot; the backend's quote is the next control.
- We maintain the loop ourselves (stop reasons, caps, retries). A retry on a cut reply is a design decision of its own, not part of this ADR.

## How we will know it was wrong

Reviewed with Tomás on Monday 25 January 2027, from the outcome log:

- more than **5 gate denials per 100 requests**: the prompt or the tool descriptions mislead the model;
- any **`escalated/turn_limit`** in a week: the loop or a tool is wrong, not the cap;
- desk tickets for over-limit jobs that the desk then **books under £1,500** in more than 1 in 10 cases: the limit
  or the estimates are wrong;
- the gate grows past **6 tools** or needs state from another system: move the check into the booking backend.
