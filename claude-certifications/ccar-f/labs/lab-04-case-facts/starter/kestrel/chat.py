"""A long case conversation: Ravi's spike.

It works on a good day: the tenant writes, the assistant answers. Past 20 messages the history is summarised to
save tokens. A message that looks upset goes to the repairs desk, with nothing attached.
"""

import copy
from dataclasses import dataclass, field

import anthropic

from .config import Config, cost_usd
from .context import compact
from .escalation import Handoff, should_escalate

PROMPT = """You are Kestrel Repairs, the repairs assistant of Kestrel Housing, a housing association.
You are chatting with a verified tenant about their repairs. Reply in three sentences at most."""

ESCALATED_REPLY = "I've passed your case to the repairs desk, and a member of the team will contact you."
SPIKE_MAX_MESSAGES = 20  # Ravi: "past 20 messages, summarise"


@dataclass
class Reply:
    status: str  # replied | escalated
    reason: str = ""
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
    records: list[dict] = field(default_factory=list)  # full maintenance records (unused by the spike)
    history: list[dict] = field(default_factory=list)
    handoffs: list[Handoff] = field(default_factory=list)

    def __post_init__(self):
        self.case = copy.deepcopy(self.case)
        if not self.history:
            self.history = [{"role": turn["role"], "content": turn["text"]} for turn in self.case["turns"]]

    def reply(self, text: str, request_type: str | None = None) -> Reply:
        """TODO steps 2 to 5: escalate on explicit criteria with a handoff and no model call; the facts block and
        the trimmed records in the system prompt of every request; compact() past config.history_max_messages."""
        n = max((turn["n"] for turn in self.case["turns"]), default=0) + 1
        self.case["turns"].append({"n": n, "role": "user", "text": text, "request_type": request_type})

        decision = should_escalate(self.case, self.policy, self.config.no_progress_turns)
        if decision.escalate:  # the desk gets a ticket with nothing in it, and calls the tenant to ask everything again
            return Reply("escalated", decision.reason, ESCALATED_REPLY)

        result = Reply("replied")
        if len(self.history) + 1 > SPIKE_MAX_MESSAGES:
            compaction = compact(self.history, self.client, self.config, PROMPT)
            result.calls += 1
            result.cost_usd += compaction.cost_usd
            result.compacted = compaction.compacted
            self.history = compaction.history

        message = {"role": "user", "content": text}
        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            system=PROMPT,
            output_config={"effort": self.config.effort},
            messages=self.history + [message],
        )
        result.calls += 1
        result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        result.text = "".join(block.text for block in response.content if block.type == "text")
        self.history += [message, {"role": "assistant", "content": result.text or "(no reply)"}]
        self.case["turns"].append({"n": n + 1, "role": "assistant", "text": result.text})
        return result
