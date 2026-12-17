"""E-mail triage, first version: Hugo asks for JSON in the prompt, prefills "{" and parses whatever comes back.

Lab 3 asks for the shape with a schema (step 1), parses only what finished (step 2), checks the meaning in code
(step 3), routes in code (step 4) and measures against Priya's labels (step 5).
"""

import json
from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config, cost_usd

CATEGORIES = ["repair", "rental", "billing", "complaint", "other"]
URGENCIES = ["today", "this_week", "whenever"]

# TODO step 1: the JSON schema of a triage: category (enum CATEGORIES), urgency (enum URGENCIES),
#   bike_id (a string or null), summary (a string); all four required, additionalProperties false.
TRIAGE_SCHEMA: dict = {}

SYSTEM = """You are an e-mail sorting assistant for Larkspur Cycles. Read the customer e-mail and answer in \
JSON with these keys: category (repair, rental, billing, complaint or other), urgency (today, this_week or \
whenever), bike_id (the bike id in the e-mail, or null) and summary (one sentence)."""


@dataclass
class Triage:
    status: str  # "parsed" | "unparsed"
    reason: str = ""  # unparsed: "refusal" | "max_tokens" | "stop_reason:<reason>" | "invalid_output"
    category: str | None = None
    urgency: str | None = None
    bike_id: str | None = None
    summary: str = ""
    request_id: str | None = None
    cost_usd: float = 0.0


@dataclass
class Routed:
    email_id: str
    triage: Triage
    problems: list[str] = field(default_factory=list)
    queue: str = "human"


@dataclass
class Accuracy:
    overall: tuple[int, int]  # (right, total)
    by_category: dict[str, tuple[int, int]]  # Priya's category -> (right, total)
    urgency: tuple[int, int]  # (right, total): the urgency decides workshop_today too


def email_prompt(email: dict) -> str:
    return f"Subject: {email['subject']}\n\n{email['body']}"


class Triager:
    """Sorts one e-mail with one call to Claude, then checks and routes it in code."""

    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )

    def request(self, email: dict) -> dict:
        # TODO step 1: max_tokens from Config.triage_max_tokens; output_config gets "format" next to "effort"
        #   ({"type": "json_schema", "schema": TRIAGE_SCHEMA}); no assistant prefill: the last turn is the user's.
        return {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "system": SYSTEM,
            "output_config": {"effort": self.config.effort},
            "messages": [
                {"role": "user", "content": email_prompt(email)},
                {"role": "assistant", "content": "{"},  # Hugo's prefill, so that the reply "is" JSON
            ],
        }

    def triage(self, email: dict) -> Triage:
        response = self.client.messages.create(**self.request(email))
        # TODO step 2: parse only after end_turn; refusal and max_tokens become Triage("unparsed", <stop reason>)
        #   without parsing, any other stop reason "stop_reason:<reason>". Text that is not the schema's shape
        #   (not JSON, not an object, a category or urgency outside the enums once lower-cased) is
        #   Triage("unparsed", "invalid_output"), never an exception: also text so deeply nested or with a number
        #   so long that json.loads itself raises (RecursionError, ValueError), a bike_id that is neither a string
        #   nor null, a summary that is not a string. A bike_id that is absent, empty or blank is never
        #   "unknown_bike" (step 3): it is "bike_required", or nothing.
        fields = json.loads("{" + "".join(block.text for block in response.content if block.type == "text"))
        result = Triage("parsed", **fields)
        result.request_id = response._request_id
        result.cost_usd = cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return result

    def process(self, email: dict) -> Routed:
        result = self.triage(email)
        problems = validate(result, data.customers().get(email.get("account_id"))) if result.status == "parsed" else []
        return Routed(email["id"], result, problems, route(result, problems))


def validate(triage: Triage, customer: dict | None) -> list[str]:
    # TODO step 3: the problems of a schema-valid triage, in this order: unknown_customer (customer is None),
    #   unknown_bike (a bike id not on the account; ignore case and outer spaces, nothing else),
    #   bike_required (repair, no bike id, more than one bike on the account), empty_summary (empty or blank).
    raise NotImplementedError("validate: step 3")


def route(triage: Triage, problems: list[str]) -> str:
    # TODO step 4: unparsed or any problem -> "human"; repair and today -> "workshop_today"; repair -> "workshop";
    #   rental -> "rentals"; billing, complaint, other -> "front_desk".
    raise NotImplementedError("route: step 4")


def accuracy(results: dict[str, Triage], labels: dict[str, dict]) -> Accuracy:
    # TODO step 5: for each labelled e-mail id, right if its result is parsed and has the label's category;
    #   a missing or unparsed result is wrong. Count (right, total) overall and per labelled category, and
    #   (right, total) for the urgency (a parsed result with the label's urgency).
    raise NotImplementedError("accuracy: step 5")
