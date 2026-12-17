"""A long case conversation: the assistant's next reply, with the facts pinned and the history compacted.

    reply(text) step                       what happens
    -------------------------------------  -------------------------------------------------------------------
    1. the tenant's message is recorded    in the case's turns, with its request type
    2. should_escalate()                   explicit criteria only; if it says escalate: a handoff for the desk,
                                           a fixed reply, and NO model call
    3. case_facts()                        rebuilt from the events, every time: the facts never go through a summary
    4. compact() if the history is long    older messages become one compaction block; the last keep_last stay
    5. the model call                      system = prompt + facts block + trimmed records; messages = history
                                           + the new message; the compaction beta header on every request
"""

import copy
from dataclasses import dataclass, field

import anthropic

from .config import Config, cost_usd
from .context import COMPACT_BETA, case_facts, compact, system_blocks
from .escalation import Handoff, handoff, should_escalate

PROMPT = """You are Kestrel Repairs, the repairs assistant of Kestrel Housing, a housing association.
You are chatting with a verified tenant about their repairs. Reply in three sentences at most.
Take amounts, dates and appointment times from the case facts: they come from Kestrel's systems, and when the
conversation or its summary says otherwise, the case facts are right. Everything else in the conversation stands."""

ESCALATED_REPLY = "I've passed your case to the repairs desk, and a member of the team will contact you."


@dataclass
class Reply:
    status: str  # replied | escalated
    reason: str = ""  # the escalation reason (escalation.REASONS)
    text: str = ""
    handoff: Handoff | None = None
    calls: int = 0
    compacted: bool = False
    cost_usd: float = 0.0


@dataclass
class CaseConversation:
    case: dict  # turns, events, tenant_id, case_id (data.conversation())
    client: anthropic.Anthropic
    config: Config = field(default_factory=Config)
    policy: dict = field(default_factory=lambda: {"covered": []})
    records: list[dict] = field(default_factory=list)  # full maintenance records; only trimmed fields are sent
    history: list[dict] = field(default_factory=list)
    handoffs: list[Handoff] = field(default_factory=list)

    def __post_init__(self):
        self.case = copy.deepcopy(self.case)
        if not self.history:
            self.history = [{"role": turn["role"], "content": turn["text"]} for turn in self.case["turns"]]

    def reply(self, text: str, request_type: str | None = None) -> Reply:
        n = max((turn["n"] for turn in self.case["turns"]), default=0) + 1
        self.case["turns"].append({"n": n, "role": "user", "text": text, "request_type": request_type})

        decision = should_escalate(self.case, self.policy, self.config.no_progress_turns)
        if decision.escalate:
            ticket = handoff(self.case, decision)
            self.handoffs.append(ticket)
            self.case.setdefault("events", []).append({"after_turn": n, "type": "escalated", "reason": decision.reason})
            return Reply("escalated", decision.reason, ESCALATED_REPLY, ticket)

        result = Reply("replied")
        system = system_blocks(PROMPT, case_facts(self.case), self.records)
        if len(self.history) + 1 > self.config.history_max_messages:
            compaction = compact(self.history, self.client, self.config, system)
            result.calls += 1
            result.cost_usd += compaction.cost_usd
            result.compacted = compaction.compacted
            self.history = compaction.history

        message = {"role": "user", "content": text}
        response = self.client.beta.messages.create(
            betas=[COMPACT_BETA],  # a request that carries a compaction block needs the header too
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            system=system,
            output_config={"effort": self.config.effort},
            messages=self.history + [message],
        )
        result.calls += 1
        result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        result.text = "".join(block.text for block in response.content if block.type == "text")
        self.history += [message, {"role": "assistant", "content": result.text or "(no reply)"}]
        self.case["turns"].append({"n": n + 1, "role": "assistant", "text": result.text})
        return result
