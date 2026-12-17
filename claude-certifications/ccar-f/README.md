# CCAR-F hands-on labs — the Kestrel Repairs assistant

Labs for the **Claude Certified Architect – Foundations** certification. One running project: *Kestrel
Housing*, a fictional housing association (4,200 homes, three estates), is building **Kestrel Repairs**, an
assistant that takes tenants' repair requests, verifies the tenant, books a contractor and hands over to the
repairs desk when it must. You are the architect on a design engagement: each lab is one design decision, made
with a small spike in Python whose tests encode the decision, and recorded in a short ADR (architecture decision
record) that you check against a rubric.

Each lab is half a day; labs 1, 5 and 6 take half a day to a day. Its `starter/` is the previous lab's
`solution/`. Shared data lives in `ccar-f/data/`, not in each `starter/`. The design plan is in
[`PLAN.md`](PLAN.md).

| Lab | Exam domains | You build | Status |
|---|---|---|---|
| [1. A rule that must hold every time lives in code, not in the prompt](labs/lab-01-loop-and-gate/) | D1 (27 %) | a tool loop driven by `stop_reason`, a verify-before-book gate and a spending cap that redirect to a human, a post-tool normaliser | ready |
| [2. A tool's name, description and errors are the agent's only map](labs/lab-02-tool-catalogue/) | D2 (18 %) | a redesigned tool catalogue with a linter, structured tool errors, at most five tools per role, a team `.mcp.json` without secrets | ready |
| [3. Valid JSON is not a correct invoice: check it in code, retry with the error](labs/lab-03-checked-extraction/) | D4 (20 %) | structured-output invoice extraction, validation in code, a retry that sends the errors, a Batches plan sized against an SLA | ready |
| [4. Facts the case depends on never go through the summary](labs/lab-04-case-facts/) | D5 (15 %) | a case-facts block outside the summary, API compaction, trimmed records, escalation on explicit criteria, a structured handoff, human review reduced segment by segment | ready |
| [5. Subagents know only what the brief says; the coordinator keeps the sources](labs/lab-05-research-coordinator/) | D1 (27 %), D5 (15 %) | a research coordinator: a plan per question, complete briefs on partitioned sources, subagents dispatched in one response and run together, local retries and typed failures, findings with their sources, conflicts side by side, coverage notes, one follow-up per gap | ready |
| [6. A rule with zero exceptions is a deny rule or a hook, not a line in CLAUDE.md](labs/lab-06-claude-code-team/) | D3 (20 %) | Claude Code for the team: a short project CLAUDE.md with imports and a path rule, deny rules, a PreToolUse guard that fails closed, a Stop hook that does not loop, a manual-only skill, a headless CI review whose verdict sets the exit code | ready |

## Setup

The commands in the labs are written for bash (Git Bash or WSL on Windows). PowerShell equivalents follow.

```bash
cd claude-certifications/ccar-f
uv sync                      # Python 3.11+, installs the pinned SDK and pytest
export ANTHROPIC_API_KEY=... # your own key (only the live commands need it)
```

```powershell
cd claude-certifications\ccar-f
uv sync
$env:ANTHROPIC_API_KEY = "..."    # only the live commands need it
```

Without `uv`: `python -m venv .venv`, activate it (`source .venv/bin/activate`; Git Bash on Windows:
`source .venv/Scripts/activate`; PowerShell: `.venv\Scripts\Activate.ps1`),
`pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`.

- **Self-check tests are offline** and free: a fake API answers, the real SDK client runs against it. Tests
  marked `live` call the real API: `uv run pytest -m live ...`.
- **Models:** `claude-sonnet-5-5` for the assistant, `claude-haiku-5-5` where a cheaper model does the job.
  Override with `KESTREL_MODEL` and `KESTREL_CHEAP_MODEL`.
- **Cost:** a few cents per lab; about $0.60 for the six labs with every optional live run. Lab 6 also needs
  Claude Code.

All data is fictional. These labs are not affiliated with or endorsed by Anthropic and contain no exam content.
