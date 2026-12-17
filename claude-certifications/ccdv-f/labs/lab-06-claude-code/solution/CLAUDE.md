# larkspur: the Larkspur Cycles desk assistant

A Python package that answers the shop's customers with the Claude API: a chat (`assistant.py`), policy answers
(`prompting.py`, graded by `evals.py`), e-mail triage (`triage.py`, nightly batch in `nightly.py`), repair booking
with tools (`booking.py`), costs (`cost.py`), and the CI review (`review.py`). Settings and prices are in
`config.py`. Shared data (policies, inbox, customers, workshop slots) is in `ccdv-f/data/`, read through `data.py`.

## Commands

- Tests: `uv run pytest` from this folder. Offline and free: a fake API answers, the real SDK client talks to it.
  Tests marked `live` call the real API and are skipped unless you pass `-m live`; do not run them unasked.
- A live command (`python -m larkspur ...`) costs money: ask before running one.

## Conventions

- Python 3.11, standard library plus the `anthropic` SDK pinned in `pyproject.toml`. Lines up to 120 characters.
- Every module opens with a docstring whose table states its rules; keep the table true when you change the code.
- A change to a rule comes with a test that fails without it. Earlier labs' tests in `tests/` must keep passing.
- Claude API calls: `output_config={"effort": "low"}`, no `temperature`, no assistant prefill, no forced
  `tool_choice` (all rejected by Sonnet 5.5). Every cost goes through `cost_of(response.usage, response.model)`.
- Models come from `Config` (`LARKSPUR_MODEL`, `LARKSPUR_CHEAP_MODEL`); never write a model id in a module.
- Customer identity comes from the session, never from the model's input (`booking.py`).
- Fictional data only: `.example` domains, invented names.

## What is enforced elsewhere

The rules that must hold are not in this file: they are in `.claude/settings.json` (deny rules: the `.env` file,
`git push`) and in the hook `.claude/hooks/guard.py` (it lets through only the few shell commands this project runs, and blocks the rest, including anything that names `.env`). If a
command is blocked, say so and stop; do not look for another way to run it.
