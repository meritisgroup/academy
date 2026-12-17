"""The good-day intake prototype: one structured-output call extracts the fields of an adverse-event report.

The JSON schema holds field names and fixed vocabularies only, never patient data: under HIPAA readiness the
schema is cached apart from the prompt, without the protections of message content.
"""

import json
from dataclasses import dataclass

import anthropic

from .config import Config

SYSTEM = """You are the intake assistant of the Verdanne Safety Desk. Extract the fields of the adverse-event
report exactly as the report states them. Dates as YYYY-MM-DD. Event terms are short lower-case medical terms,
one per distinct event. Use "unknown" when the report does not say."""

OUTCOMES = ["recovered", "recovering", "not_recovered", "fatal", "unknown"]

SCHEMA = {
    "type": "object",
    "properties": {
        "initials": {"type": "string"},
        "onset_date": {"type": "string"},
        "event_terms": {"type": "array", "items": {"type": "string"}},
        "outcome": {"type": "string", "enum": OUTCOMES},
        "serious": {"type": "boolean"},
    },
    "required": ["initials", "onset_date", "event_terms", "outcome", "serious"],
    "additionalProperties": False,
}


@dataclass
class CaseFields:
    initials: str
    onset_date: str
    event_terms: list[str]
    outcome: str
    serious: bool
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0  # lab 2: what the prompt cache served
    cache_creation_input_tokens: int = 0  # lab 2: what this call wrote to the cache


def extract_case(client: anthropic.Anthropic, report: str, config: Config | None = None) -> CaseFields:
    config = config or Config()
    response = client.messages.create(
        model=config.cheap_model,
        max_tokens=config.max_tokens,
        system=SYSTEM,
        output_config={"effort": config.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": report}],  # the report, and so the PHI, only in message content
    )
    if response.stop_reason != "end_turn":
        raise ValueError(f"intake stopped on {response.stop_reason}: nothing to store")
    fields = json.loads(next(block.text for block in response.content if block.type == "text"))
    return CaseFields(
        **fields, input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens
    )
