# CCDV-P hands-on labs — the Fernbrook support agent

Labs for the **Claude Certified Developer – Professional** certification. One running project:
the customer support agent of *Fernbrook Logistics*, a fictional freight company. It reads
tickets, looks up the customer account, searches a knowledge base and replies. You receive a
version that works on a good day; each lab takes it one step closer to production.

Each lab is half a day, except labs 3, 6 and 8, which take half a day to a day. Its `starter/` is the previous
lab's `solution/`. Shared data (tickets, customers, knowledge base, traces, red-team cases, fleet backlog) lives in
`ccdv-p/data/`, not in each `starter/`.

| Lab | Exam domains | You build | Status |
|---|---|---|---|
| [1. Reliability](labs/lab-01-reliability/) | D2 (20 %) | failure classification, SDK retries, model fallback, stop reasons, circuit breaker | ready |
| [2. Grounding and change](labs/lab-02-grounding/) | D2 (20 %) | BM25 retrieval measured offline, citable search results, ungrounded replies held back, versioned prompts with progressive rollout and kill switch | ready |
| [3. Observability and incidents](labs/lab-03-observability/) | D3, D4 (22 %) | OpenTelemetry traces on top of the SDK's own spans, no content by default, token and cost metrics, failure-cohort analysis of 500 traces, burn-rate alert, postmortem and regression test | ready |
| [4. Evaluation](labs/lab-04-evaluation/) | D5 (12 %) | golden set with code graders tested on null and live runs, LLM judge calibrated against human labels (Cohen's kappa, position bias, both orders, rubric with structured output), release gate that names the regression | ready |
| [5. Guardrails](labs/lab-05-guardrails/) | D7 (11 %) | policy outside the model before every tool call (account scope, recipient allowlist with human approval, caps, audit without content), red-team suite with an obedient fake model and false-positive / false-negative counts, PII redaction and cross-account checks, workload identity | ready |
| [6. Cost, latency and context](labs/lab-06-cost-latency/) | D6 (8 %), D1 (17 %) | prompt caching that hits (stable prefix, breakpoints, cache priced per model), cost per resolved ticket and monthly forecast, triage and cascade measured against one cheaper model, nightly digest on the Batches API, streaming and prefetch for the first word, context editing and its cost to the cache | ready |
| [7. Durable multi-agent](labs/lab-07-multi-agent/) | D1 (17 %) | when not to use multi-agent, a supervisor with structured output and workers in parallel with isolated context and typed results, SQLite checkpoints and resume after a crash, an idempotent outbox, a model change under a waiting run, human approval as persisted state | ready |
| [8. Coding-agent fleet](labs/lab-08-agent-fleet/) | D8 (10 %) | headless Claude Code (`claude -p`) on this code base: tasks in waves by the files they touch, one worktree each, capped and allowlisted, verified then rebased and fast-forwarded one by one; organization settings with deny rules, a PreToolUse hook and an MCP allowlist; an AI reviewer in shadow mode until precision and false blocks hold; an unattended CI first responder with a checkpoint that proposes a patch or escalates | ready |

## Setup

The commands in the labs are written for bash (Git Bash or WSL on Windows). PowerShell equivalents:

```bash
cd claude-certifications/ccdv-p
uv sync                      # Python 3.11+, installs the pinned SDKs and pytest
export ANTHROPIC_API_KEY=... # your own key (only the live commands need it)
uv run pytest labs/lab-01-reliability/starter
```

```powershell
cd claude-certifications\ccdv-p
uv sync
$env:ANTHROPIC_API_KEY = "..."    # only the live commands need it
uv run pytest labs/lab-01-reliability/starter
```

Without `uv`: `python -m venv .venv`, activate it (`source .venv/bin/activate`; Git Bash on Windows:
`source .venv/Scripts/activate`; PowerShell: `.venv\Scripts\Activate.ps1`),
`pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`.

- **Self-check tests are offline** and free: a fake API answers, the real SDK client runs
  against it. Tests marked `live` call the real API: `uv run pytest -m live ...`.
- **Models:** `claude-sonnet-5-5` with `claude-haiku-5-5` as fallback. Override with
  `FERNBROOK_MODEL` and `FERNBROOK_FALLBACK_MODEL`.
- **Cost:** about one cent per ticket on Sonnet 5.5, at `effort: low`.

## Verified

| | |
|---|---|
| SDK | `anthropic` 2.22.0, `opentelemetry-sdk` 1.46.1 |
| Claude Code (lab 8) | 2.1.350 |
| Last run against the live API | 2026-12-16 |

All data is fictional. These labs are not affiliated with or endorsed by Anthropic and contain
no exam content.
