"""A secret scan for a team's committed MCP configuration (.mcp.json).

    in the file                                         verdict
    --------------------------------------------------  --------------------------------------------------------
    "Bearer ${KESTREL_MAINTENANCE_TOKEN}"               fine: Claude Code expands ${VAR} from each developer's
                                                        environment (also ${VAR:-default})
    "Bearer kmt_live_..." (any case, any header name)   a literal credential
    "token": "...", "X-Api-Key": "..."                  a literal value under a secret-looking key
    "Bearer kmt_" + "live_..."                          the same credential, split to dodge a scanner
    "\\u0042earer kmt_live_..."                          the same credential, JSON-escaped
    "${TOKEN:-kmt_live_...}"                            a credential hidden in the default value
    "$KESTREL_MAINTENANCE_TOKEN"                        not the documented form: sent as the literal text
    a 32-character run of letters and digits            an encoded secret, until proved otherwise
    https://user:password@host                          a credential in a URL

Fail closed: what is not text cannot be scanned, and that is a finding too. Findings never repeat the secret.
"""

import json
import re
import unicodedata

REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")
UNBRACED = re.compile(r"\$(?!\{)[A-Za-z_][A-Za-z0-9_]*")
CONCATENATION = re.compile(r"[\"']\s*\+\s*[\"']")
SCHEME = re.compile(r"\b(bearer|basic|token)\s+([^\s\"',}]{8,})", re.IGNORECASE)
SECRET_KEY = re.compile(r'"([^"]*(?:token|secret|passw(?:or)?d|api[-_]?key|authori[sz]ation|credential)[^"]*)"\s*:\s*"([^"]*)"',
                        re.IGNORECASE)
BLOB = re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}")
URL_CREDENTIAL = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s\"@:]+:[^/\s\"@]+@", re.IGNORECASE)


def _views(text: str) -> list[str]:
    """The text as written, and as a JSON reader would decode it (escapes resolved)."""
    text = CONCATENATION.sub("", unicodedata.normalize("NFKC", text))
    views = [text]
    try:
        views.append(json.dumps(json.loads(text), ensure_ascii=False))
    except ValueError:
        pass
    return views


def _hint(secret: str) -> str:
    return secret[:4] + "..."


def scan_for_secrets(text: object) -> list[str]:
    if not isinstance(text, str):
        return [f"cannot scan a {type(text).__name__}: only text can be committed after a scan"]
    findings: list[str] = []
    for view in _views(text):
        for match in UNBRACED.finditer(view):
            findings.append(f"{match.group(0)} is not expanded: write ${{{match.group(0)[1:]}}}")
        expanded = REFERENCE.sub(lambda m: m.group(2) or "", view)  # ${VAR} -> nothing, ${VAR:-default} -> default
        for match in SCHEME.finditer(expanded):
            findings.append(f"literal credential after {match.group(1)!r} ({_hint(match.group(2))})")
        for match in SECRET_KEY.finditer(expanded):
            value = re.sub(r"\b(bearer|basic|token)\b", "", match.group(2), flags=re.IGNORECASE).strip()
            if len(value) >= 6 and not value.lower().startswith(("http://", "https://")):
                findings.append(f"literal value under {match.group(1)!r} ({_hint(value)})")
        for match in BLOB.finditer(expanded):
            blob = match.group(0)
            if re.search(r"[0-9]", blob) and re.search(r"[A-Za-z]", blob):
                findings.append(f"encoded secret? {len(blob)} characters ({_hint(blob)})")
        for match in URL_CREDENTIAL.finditer(expanded):
            findings.append(f"credential in a URL ({_hint(match.group(0))})")
    return list(dict.fromkeys(findings))
