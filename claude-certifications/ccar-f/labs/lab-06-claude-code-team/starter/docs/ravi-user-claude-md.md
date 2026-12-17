# Exhibit: Ravi's ~/.claude/CLAUDE.md (copied on 19 January 2027, with his permission)

This file lives in Ravi's home folder: Claude Code loads it in every project **on his machine only**. A new
developer's machine does not have it. Lines marked [team] are the kestrel team's conventions; the others are Ravi's.

```markdown
# My notes for Claude (all my projects)

- Answer me in short bullet points; no summary at the end.                                  [Ravi]
- Throwaway scripts go in ~/scratch, never in a repository.                                 [Ravi]
- I review diffs in VS Code: show me file paths I can click.                                [Ravi]

## kestrel (work)

- Run the tests with `uv run pytest`, never bare `pytest`: the environment is uv's.         [team]
- kestrel/generated/ is GENERATED. NEVER edit it. After changing kestrel/catalogue.py, run
  `uv run python -m kestrel.gen_schemas`.                                                    [team]
- Models come from KESTREL_MODEL and KESTREL_CHEAP_MODEL, never a model name in a module.  [team]
- Every tool failure goes through tool_error() (kestrel/tool_errors.py).                    [team]
- Shared data in ccar-f/data/ is additive only.                                             [team]
- Tests are offline: the fake API in tests/fakes.py (FakeAPI over httpx2.MockTransport),
  the real SDK client, no network, no key. Live tests are marked @pytest.mark.live.         [team]
- British English in prose and in messages to tenants.                                      [team]
- Commit messages: imperative, feat(kestrel): ... / fix(kestrel): ...                       [team]
- NEVER git push --force. Ask me first.                                                      [team]
```
