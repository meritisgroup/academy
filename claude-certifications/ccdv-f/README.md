# CCDV-F hands-on labs — the Larkspur desk assistant

Labs for the **Claude Certified Developer – Foundations** certification. One running project: the desk assistant
of *Larkspur Cycles*, a fictional bicycle repair and rental shop with three workshops. Customers write to the front
desk by chat and e-mail; the assistant learns to answer them, sort them and book repairs, one skill per lab.

Each lab takes about 1 h 30 to 3 h 30: about 13 h 30 in all. Its `starter/` is the previous lab's `solution/`. Shared
data (shop facts, conversations, policies, inbox, workshop slots, model comparison) lives in `ccdv-f/data/`, not in each `starter/`.

| Lab | Exam domains | You build | Status |
|---|---|---|---|
| 1. Messages | D2 (20 %) | a chat that sends the whole conversation, reads the stop reason, lets the SDK retry what is worth retrying, and logs request ids and cost | ready |
| 2. Prompting | D6 (15 %), D4 (10 %) | answers from the shop policies in tags, a way to say "not in our policies", code graders and a balanced test set | ready |
| 3. Triage | D1 (17 %), D6 (15 %), D4 (10 %) | e-mail triage with structured outputs, meaning checked in code, routing in code, accuracy against labels | ready |
| 4. Tools | D8 (10 %), D7 (8 %), D1 (17 %) | a bounded tool loop that books repairs: every tool_use answered, errors as results, identity from the session, a person approves fees | ready |
| 5. Cost | D5 (12 %), D2 (20 %) | cost from every usage field, the cheapest model that passes every slice, a cached stable prefix, a nightly batch matched by `custom_id`, streamed replies with mid-stream errors | ready |
| 6. Claude Code | D3 (8 %), D7 (8 %) | a short CLAUDE.md, deny and allow rules, a PreToolUse hook that fails closed, a headless review in CI | ready |

At the end of lab 6, the assistant chats, answers from the policies, sorts the inbox at night, books repairs, knows
what it costs, and the code base has a Claude Code setup whose rules hold: what must not happen is enforced by
settings and a hook, not asked for in CLAUDE.md.

## Setup

The commands in the labs are written for bash (Git Bash or WSL on Windows), with a PowerShell line next to them.
Every command starts from the **root of the cloned repository** (the folder named `academy`), then `cd`
into `claude-certifications/ccdv-f`:

```bash
cd claude-certifications/ccdv-f
uv sync                      # Python 3.11+, installs the pinned SDK and pytest
export ANTHROPIC_API_KEY=... # your own key (only the live commands need it)
```

```powershell
cd claude-certifications\ccdv-f
uv sync
$env:ANTHROPIC_API_KEY = "..."    # only the live commands need it
```

**No `uv` yet?** On Windows, in PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
(on macOS and Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`), then open a new terminal. Other ways:
https://docs.astral.sh/uv/getting-started/installation/.

Without `uv` at all: `python -m venv .venv`, activate it (`source .venv/bin/activate`; Git Bash on Windows:
`source .venv/Scripts/activate`; PowerShell: `.venv\Scripts\Activate.ps1`),
`pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`. Then read
`uv run pytest ...` in the labs as `python -m pytest ...` (with the environment active) or
`.venv/bin/python -m pytest ...` (`.venv\Scripts\python -m pytest ...` in PowerShell).

- **Self-check tests are offline** and free: a fake API answers, the real SDK client runs against it. Tests marked
  `live` call the real API: `uv run pytest -m live ...`.
- **Models:** `claude-sonnet-5-5`, and `claude-haiku-5-5` where a cheaper model is enough. Override with
  `LARKSPUR_MODEL` and `LARKSPUR_CHEAP_MODEL`.
- **Lab 6** also needs Claude Code, for its live command only (install: https://code.claude.com/docs/en/setup). It has you put a fake key in a `.env` file:
  `ccdv-f/.gitignore` keeps `.env` and `.claude/settings.local.json` out of git.

All data is fictional. These labs are not affiliated with or endorsed by Anthropic and contain no exam content.
