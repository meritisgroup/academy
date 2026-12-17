"""A secret scan for a team's committed MCP configuration (.mcp.json).

    in the file                                         verdict
    --------------------------------------------------  --------------------------------------------------------
    "Bearer ${KESTREL_MAINTENANCE_TOKEN}"               fine: Claude Code expands ${VAR} from each developer's
                                                        environment (also ${VAR:-default}; documented, not run here)
    kmt_live_... / kmt_test_... anywhere                the maintenance system's own token prefix, in any field
    "Bearer kmt_live_..." (any case, any header name)   a literal credential
    "token": "...", "X-Api-Key": ["..."], {"v": "..."}  a literal value under a secret-looking key, at any depth
                                                        (strings, numbers, lists, objects)
    "args": ["--token", "..."], "--api-key=..."         a secret on a command line
    ?access_token=..., KESTREL_TOKEN=...                a secret in a query string or an env-file line
    "Bearer kmt_" + "live_..."                          the same credential, split to dodge a scanner
    "\\u0042earer kmt_live_..."                          the same credential, JSON-escaped
    zero-width characters inside a word                 removed before reading ("Bea<ZWSP>rer")
    "${TOKEN:-kmt_live_...}"                            a credential hidden in the default value
    "$KESTREL_MAINTENANCE_TOKEN"                        not the documented form (the docs describe ${VAR} only);
                                                        we assume it is sent as the literal text. "$schema" is fine
    a 32-character run of letters and digits            an encoded secret, until proved otherwise (from 40
                                                        characters on, mixed case is enough); UUIDs are fine
    https://user:password@host                          a credential in a URL, whatever the scheme

Fail closed: what is not text cannot be scanned, and that is a finding too. A finding names the rule and the key
and gives a length; it never repeats any character of the secret. The scan is linear in the size of the text.
Known false positive: a long package name with digits (a 32-character run of letters, digits and hyphens) is read
as an encoded secret; rename it or put it in an environment variable.
"""

import json
import re
import unicodedata

REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")
UNBRACED = re.compile(r"\$(?!\{)[A-Za-z_][A-Za-z0-9_]*")
CONCATENATION = re.compile(r"[\"']\s*\+\s*[\"']")
WORDS = r"(?:token|secret|passw[a-z]*|pwd|api[-_ ]?key|authori[sz]ation|credential|private[-_ ]?key|(?<![a-z])auth(?![a-z])|(?<![a-z])key(?![a-z]))"
SECRET_KEY_NAME = re.compile(WORDS, re.IGNORECASE)
SCHEME = re.compile(r"\b(bearer|basic|token)(?:\s+|%20)([^\s\"',}&]{8,})", re.IGNORECASE)
SECRET_KEY = re.compile(r'"([^"]{0,80}%s[^"]{0,80})"\s*:\s*"([^"]*)"' % WORDS, re.IGNORECASE)
PREFIX = re.compile(r"kmt_(?:live|test)_[A-Za-z0-9]{8,}", re.IGNORECASE)  # the maintenance system's token shape
NAMED = r"[\w.-]{0,40}?(?:token|secret|passw[a-z]*|pwd|api-?key|apikey|auth|credential|key)[\w.-]{0,40}"
QUERY = re.compile(r"[?&;](%s)=([^&\s\"'#]{4,})" % NAMED, re.IGNORECASE)
FLAG = re.compile(r"(?<![\w-])--?(%s)=([^\s\"']{4,})" % NAMED, re.IGNORECASE)
FLAG_NAME = re.compile(r"--?%s" % NAMED + "$", re.IGNORECASE)
ENV_LINE = re.compile(r"(?:^|[\s\"'])([A-Z][A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|PWD|APIKEY|API_KEY|AUTH|CREDENTIAL|KEY)"
                      r"[A-Z0-9_]*)=([^\s\"'&]{4,})", re.MULTILINE)
BLOB = re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}")
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
URL_CREDENTIAL = re.compile(r"(?<![A-Za-z0-9+.-])[a-z][a-z0-9+.-]*://[^/\s\"@:]+:[^/\s\"@]+@", re.IGNORECASE)
NOT_SECRETS = {"none", "null", "true", "false"}


def _clean(text: str) -> str:
    """NFKC, then every invisible format character (zero-width space and joiner, BOM, soft hyphen) removed."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text) if unicodedata.category(ch) != "Cf")


def _views(text: str) -> list[tuple[str, object]]:
    """The text as written, and as a JSON reader would decode it (escapes resolved), with the parsed value."""
    text = CONCATENATION.sub("", _clean(text))
    views: list[tuple[str, object]] = [(text, None)]
    try:
        parsed = json.loads(text)
        views.append((_clean(json.dumps(parsed, ensure_ascii=False)), parsed))
    except (ValueError, RecursionError):
        pass
    return views


def _expand(text: str) -> str:
    return REFERENCE.sub(lambda m: m.group(2) or "", text)  # ${VAR} -> nothing, ${VAR:-default} -> default


def _is_secret_value(value: str) -> bool:
    value = re.sub(r"\b(bearer|basic|token)\b", "", _expand(_clean(value)), flags=re.IGNORECASE).strip()
    return len(value) >= 4 and value.lower() not in NOT_SECRETS and not value.lower().startswith(("http://", "https://"))


def _label(key: object) -> str:
    return _clean(str(key))[:40]


def _walk(node: object, secret_key: str | None, findings: list[str]) -> None:
    """A value under a secret-named key is a secret, however deep: strings, numbers, lists, objects."""
    if isinstance(node, dict):
        for key, value in node.items():
            named = _label(key) if SECRET_KEY_NAME.search(_clean(str(key))) else secret_key
            _walk(value, named, findings)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            following = node[index + 1] if index + 1 < len(node) else None
            if (isinstance(item, str) and FLAG_NAME.fullmatch(_clean(item)) and isinstance(following, str)
                    and not following.startswith("-") and _is_secret_value(following)):
                findings.append(f"literal value after the argument {_label(item)!r} ({len(following)} characters)")
            _walk(item, secret_key, findings)
    elif secret_key is not None:
        if isinstance(node, str) and _is_secret_value(node):
            findings.append(f"literal value under {secret_key!r} ({len(node)} characters)")
        elif isinstance(node, (int, float)) and not isinstance(node, bool) and len(str(node)) >= 6:
            findings.append(f"literal number under {secret_key!r}")


def scan_for_secrets(text: object) -> list[str]:
    if not isinstance(text, str):
        return [f"cannot scan a {type(text).__name__}: only text can be committed after a scan"]
    findings: list[str] = []
    for view, parsed in _views(text):
        for match in UNBRACED.finditer(view):
            if view[max(0, match.start() - 1):match.start()] == '"' and re.match(r'"\s*:', view[match.end():match.end() + 8]):
                continue  # "$schema": a JSON key, not a variable
            findings.append(f"{match.group(0)} is not expanded: write ${{{match.group(0)[1:]}}}")
        expanded = _expand(view)
        for match in SCHEME.finditer(expanded):
            value = match.group(2)
            if match.group(1).lower() == "token" and not re.search(r"[0-9_]", value):
                continue  # "token authentication" is English, not a credential
            findings.append(f"literal credential after {match.group(1).lower()!r} ({len(value)} characters)")
        for match in PREFIX.finditer(expanded):
            findings.append(f"a Kestrel maintenance token ({len(match.group(0))} characters)")
        for match in SECRET_KEY.finditer(expanded):
            if _is_secret_value(match.group(2)):
                findings.append(f"literal value under {_label(match.group(1))!r} ({len(match.group(2))} characters)")
        for rule, label in ((QUERY, "query parameter"), (FLAG, "argument"), (ENV_LINE, "variable")):
            for match in rule.finditer(expanded):
                findings.append(f"literal value in the {label} {_label(match.group(1))!r} ({len(match.group(2))} characters)")
        for match in BLOB.finditer(expanded):
            blob = match.group(0).rstrip("=")
            if UUID.fullmatch(blob) or not re.search(r"[A-Za-z]", blob):
                continue
            mixed = re.search(r"[0-9]", blob) or (re.search(r"[A-Z]", blob) and re.search(r"[a-z]", blob))
            if (len(blob) >= 40 and mixed) or re.search(r"[0-9]", blob):
                findings.append(f"encoded secret? {len(blob)} characters")
        for match in URL_CREDENTIAL.finditer(expanded):
            findings.append("credential in a URL")
        if parsed is not None:
            _walk(json.loads(view), None, findings)
    return list(dict.fromkeys(findings))
