# Architecture of kestrel (imported by CLAUDE.md)

| Module | What it does |
|---|---|
| `assistant.py` | the tool loop on the Messages API, driven by `stop_reason` (lab 1) |
| `gate.py` | the gate every tool call passes first: verify before book, the £1,500 limit (lab 1) |
| `catalogue.py` | the tools each role gets, and their linter (lab 2); source of `kestrel/generated/` |
| `tool_errors.py` | `tool_error()`: every tool failure as category, retryable flag, next step (lab 2) |
| `invoices.py`, `batch.py` | invoice extraction checked in code, the nightly batch (lab 3) |
| `context.py`, `escalation.py`, `review.py` | case facts outside the summary, escalation, review per segment (lab 4) |
| `research.py` | the board's research coordinator and its subagents (lab 5) |
| `gen_schemas.py` | writes `kestrel/generated/schemas.py` from the catalogue |
| `config.py`, `data.py` | settings (models from `KESTREL_MODEL`, `KESTREL_CHEAP_MODEL`) and the shared data loaders |

Decisions and their reasons are in `docs/adr/` (ADR-001 to ADR-006). Read the ADR before changing what it decided.
