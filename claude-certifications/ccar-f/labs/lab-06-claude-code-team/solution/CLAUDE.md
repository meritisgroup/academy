# Kestrel Repairs

The repairs assistant of Kestrel Housing (fictional): it takes tenants' repair requests, verifies the tenant, books
a contractor and hands over to the repairs desk. Python 3.11+, one package, `kestrel/`, tested offline.

@docs/claude/architecture.md
@docs/claude/conventions.md

## Commands

- Tests: `uv run pytest` from this folder. Offline, free, a few seconds. Never bare `pytest`: the environment is uv's.
- One lab's tests: `uv run pytest tests/test_lab06.py`.
- Regenerate the tool schemas after changing `kestrel/catalogue.py`: `uv run python -m kestrel.gen_schemas`.
- Live checks call the paid API: run them only when asked (`uv run pytest -m live ...`).

## Enforced, not asked

These hold whatever this file says. They are listed so you know why a call is refused, and what to do instead.

- `kestrel/generated/` is written by the generator only. A deny rule (`Edit(/kestrel/generated/**)`) and
  `hooks/guard.py` refuse edits and shell writes there. Change `kestrel/catalogue.py`, then run the generator.
- No force push, in any form: deny rules and `hooks/guard.py`. If history must be rewritten, a person does it.
- One plain command per shell call (git, `uv run pytest`, cat, grep, head, ls): no pipe, `&&`, `;`, redirection or
  `$()`. `hooks/guard.py` refuses anything else and says why; `.claude/` and `hooks/` are not yours to edit.
- A turn does not end with red checks: `hooks/stop_lint.py` runs `compileall` and the tests when you stop.
- `/deploy` is started by a person, never by you: the skill has `disable-model-invocation: true`.

Settings live in `.claude/settings.json` (committed, the team's). Your own preferences go in
`.claude/settings.local.json` or `~/.claude/`, never here. Secrets never go in any of these files.

## When you are unsure

Ask before changing a public function's signature, a shared file in `ccar-f/data/`, or a test's expected value.
