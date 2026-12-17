---
paths:
  - "**/tests/**/*.py"
---

# Writing tests for kestrel

- Offline and free: the fake API in `tests/fakes.py` (`FakeAPI` over `httpx2.MockTransport`) with the real SDK
  client. No network, no key, under a minute for the whole suite.
- A test that calls the real API is marked `@pytest.mark.live` and costs at most 5 cents; say the cost in its
  docstring.
- A test names the rule it protects, and fails when the line that implements the rule is removed. Before you call a
  test done, delete that line and watch it go red.
- Security checks are tested adversarially: other spellings, wrappers, unicode, separators, malformed or null input.
  What the check cannot read, it refuses.
- Never change an expected value to make a test pass; ask.
