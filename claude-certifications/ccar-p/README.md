# CCAR-P hands-on labs — the Verdanne Safety Desk

Labs for the **Claude Certified Architect – Professional** certification. One running project:
the *Safety Desk* of *Verdanne Clinical Research*, a fictional contract research organisation that runs
clinical trials at 140 sites in the EU and the US. The Safety Desk receives adverse-event reports from the
sites, extracts and triages them, drafts the case narrative a physician signs, and submits serious cases to the
authorities. Some of its data is protected health information (PHI) under a HIPAA business associate agreement.

You are the architect. Each lab takes one architecture decision and makes it checkable: a small prototype or a
decision harness in Python whose tests encode the architecture (pattern and platform choice, capacity, routing,
policy, failure modes), and an **ADR** (architecture decision record) you write and self-assess against the lab's
`rubric.md`.

Each lab's `starter/` is the previous lab's `solution/`. Shared data lives in `ccar-p/data/`, not in each
`starter/`.

| Lab | Exam domains | You build | Status |
|---|---|---|---|
| 1. Solution design (`labs/lab-01-solution-design/`) | D1 (18 %), D5 | pattern, surface and organisation per workload; feature eligibility checked against the data arrangement; human gates; ADR-001 | ready |
| 2. Models and context (`labs/lab-02-models-context/`) | D2 (13 %), D4 | cheapest tier and effort that meets every bar, from recorded runs; requests built in cache order; context strategy per agent and arrangement | ready |
| 3. Agents and integration (`labs/lab-03-agents-integration/`) | D3 (21 %), D1 | orchestrator-workers with typed briefs; per-agent tool allowlists; MCP gateway (authorization URLs, consent); idempotent side effects | ready |
| 4. Capacity (`labs/lab-04-capacity/`) | D3 (21 %) | the binding limit at the busiest minute, as each limiter counts; real time or batch per job, never PHI on Batches; batch results joined by `custom_id`; spend limits that halt, rate limits and stream errors that retry | ready |
| 5. Evaluation (`labs/lab-05-evaluation/`) | D4 (17 %) | criteria agreed before the run, every one reported; an eval set stratified to production with no prompt example; code graders and a judge checked against a physician's labels; paired comparison with the trials a gap needs; pin, retune, rebaseline or defer | ready |
| 6. Governance (`labs/lab-06-governance/`) | D5 (16 %) | every request checked before it leaves, PHI never re-routed; Managed Agents permission policies resolved as documented, `always_ask` on irreversible tools, stale sessions found; one bounded workspace per sponsor; audit from platform events; injection suite; risks ranked by residual exposure | ready |
| 7. Rollout and lifecycle (`labs/lab-07-rollout-lifecycle/`) | D7 (8 %), D6 (7 %) | Claude Code settings resolved across five scopes, what a repository cannot impose; managed deny rules and a PreToolUse hook that fails closed on every spelling of a PHI path; headless CI with `--bare --setting-sources user` and its JSON checked before use; a contract linter that rewrites promises into what can be measured | ready |

Domain weights are as published in exam guide v1.1, as reported by third-party sources; check Anthropic's Partner
Academy for the official guide.

## Setup

The commands in the labs are written for bash (Git Bash or WSL on Windows). PowerShell equivalents:

```bash
cd claude-certifications/ccar-p
uv sync                      # Python 3.11+, installs the pinned SDKs and pytest
export ANTHROPIC_API_KEY=... # your own key (only the live commands need it)
```

```powershell
cd claude-certifications\ccar-p
uv sync
$env:ANTHROPIC_API_KEY = "..."    # only the live commands need it
```

Without `uv`: `python -m venv .venv`, activate it (`source .venv/bin/activate`; Git Bash on Windows:
`source .venv/Scripts/activate`; PowerShell: `.venv\Scripts\Activate.ps1`),
`pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`.

- **Commands without `uv`.** Every lab command is written with `uv` ([install uv](https://docs.astral.sh/uv/getting-started/installation/)).
  With the `.venv` you created above, map each one: `uv run pytest ARGS` becomes `.venv\Scripts\python -m pytest ARGS`
  (PowerShell), `.venv/Scripts/python -m pytest ARGS` (Git Bash on Windows) or `.venv/bin/python -m pytest ARGS`
  (macOS, Linux); `uv run python -m verdanne ARGS` becomes the same interpreter with `-m verdanne ARGS`.
- **Self-check tests are offline** and free. Tests marked `live` call the real API: `uv run pytest -m live ...`.
- **Models:** `claude-sonnet-5-5` and `claude-haiku-5-5` for cheap steps. Override with `VERDANNE_MODEL` and
  `VERDANNE_CHEAP_MODEL`.
- **Cost:** a few cents per lab for the optional live runs.
- **Lab 7's live check** runs [Claude Code](https://code.claude.com/docs/en/setup) (`claude` on your PATH) in headless
  mode with your API key.

All data is fictional. These labs are not affiliated with or endorsed by Anthropic and contain no exam content.
