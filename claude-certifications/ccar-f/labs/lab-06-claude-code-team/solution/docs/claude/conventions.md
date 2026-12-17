# Conventions of the kestrel team (imported by CLAUDE.md)

- Models come from `Config` (`KESTREL_MODEL`, `KESTREL_CHEAP_MODEL`), never a model name written in a module.
- Every tool failure goes through `tool_error()` in `kestrel/tool_errors.py`: no bare "Operation failed", and an
  empty search result is an empty list, not an error.
- A rule that must hold every time lives in code (the gate, a validator, a hook), not in a prompt.
- Shared data in `ccar-f/data/` is additive only: add a file, never change a record a test relies on.
- British English in prose and messages to tenants.
- Commit messages: imperative, `feat(kestrel): ...`, `fix(kestrel): ...`.
