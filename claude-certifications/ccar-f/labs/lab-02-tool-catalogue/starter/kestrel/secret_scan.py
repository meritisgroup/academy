"""A secret scan for a team's committed MCP configuration (.mcp.json)."""


def scan_for_secrets(text: object) -> list[str]:
    """One finding per secret (never repeating the secret itself); [] when the text is safe to commit."""
    raise NotImplementedError("TODO step 4: literal credentials in any spelling; ${VAR} references are fine")
