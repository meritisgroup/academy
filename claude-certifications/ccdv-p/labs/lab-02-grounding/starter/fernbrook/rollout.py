"""Versioned prompts and their progressive rollout. Lab 2, step 4."""

from functools import lru_cache
from pathlib import Path

from .config import Config

PROMPTS = Path(__file__).parent / "prompts"


@lru_cache
def load_prompt(version: str) -> str:
    return (PROMPTS / f"{version}.md").read_text(encoding="utf-8").strip()


class PromptRouter:
    def __init__(self, config: Config):
        self.config = config

    def version_for(self, account_id: str) -> str:
        """TODO (step 4): candidate for `rollout_percent` % of accounts, the same answer every time
        and in every process; stable for everyone when the kill switch is on."""
        return self.config.prompt_stable
