"""A secret scan for a team's committed MCP configuration (.mcp.json).

Step 4 of the README lists what it must find: literal credentials in any spelling and at any depth, the
`kmt_live_` token anywhere, secrets in `args`, query strings and env-file lines, a 32-character encoded run,
URLs with a password; and what it must let through: `${VAR}`, UUIDs, `$schema`. Findings never repeat the secret.
"""


def scan_for_secrets(text: object) -> list[str]:
    """One finding per secret (never repeating the secret itself); [] when the text is safe to commit."""
    raise NotImplementedError("TODO step 4: see the README: every spelling, no false alarm, linear time")
