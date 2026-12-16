"""Versioned prompts and their progressive rollout.

    account_id ──sha256("<candidate>:<account_id>")──► bucket 0..99 ──< rollout_percent ?──► candidate
                                                                     └── otherwise ────────► stable
    kill switch on, or flag file unreadable ─────────────────────────────────────────────► stable

- Per account, not per ticket: a customer sees one behaviour across their tickets, and a cohort
  can be compared with the other (lab 3).
- sha256, not `hash()`: Python salts `hash()` per process, so two workers would disagree.
- The candidate's name salts the hash: each rollout picks its own first accounts, and raising
  the percentage only adds accounts, it never moves one back.
- The flag file is read for every ticket: rolling back is editing a file, not a deploy.
"""

import hashlib
import json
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

    def flags(self) -> dict:
        flags = {"rollout_percent": self.config.rollout_percent, "kill_switch": self.config.kill_switch}
        if self.config.rollout_file:
            try:
                flags.update(json.loads(Path(self.config.rollout_file).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                flags["kill_switch"] = True  # a switch we cannot read must fail safe, to the stable prompt
        return flags

    def bucket(self, account_id: str) -> int:
        digest = hashlib.sha256(f"{self.config.prompt_candidate}:{account_id}".encode()).digest()
        return int.from_bytes(digest[:8], "big") % 100

    def version_for(self, account_id: str) -> str:
        flags = self.flags()
        if flags["kill_switch"] or self.bucket(account_id) >= flags["rollout_percent"]:
            return self.config.prompt_stable
        return self.config.prompt_candidate
