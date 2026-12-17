"""Readers for the Claude Code files of this project, for the lab 6 tests. Standard library only (no YAML package).

Each reader follows the docs read on 17 December 2026 (code.claude.com/docs/en/...):

    frontmatter(text)              the YAML between the first two `---` lines of a skill or a rule, in the subset these
                                   files use; anything real YAML would refuse or read differently is a ValueError
                                   (memory: "If the YAML between the markers doesn't parse, Claude Code ignores the
                                   frontmatter and loads the rule as if it had no paths")
    path_glob_matches(p, path)     a rule's `paths` pattern against a path relative to the project
    edit_rule_matches(p, path)     an Edit(...) permission pattern, gitignore style (permissions: "How path patterns
                                   match"): //abs, ~/home, /project-relative, relative
    bash_rule_matches(rule, cmd)   a Bash(...) permission pattern against one simple command ("Wildcard patterns")
    imports(text)                  the @path imports of a CLAUDE.md, outside code spans and fenced blocks (memory)
    ci_command(script, root)       the `claude` command line of a shell script, with $(cat file) and ${VAR:-default}
                                   filled in, as an argv list
"""

import json
import re
import shlex
from fnmatch import fnmatchcase
from pathlib import Path

PLAIN_START_FORBIDDEN = tuple("*&!|>%@`[{")  # YAML indicators a plain scalar cannot start with


def _scalar(value: str) -> object:
    value = value.strip()
    if value.startswith('"'):
        return json.loads(value)
    if value.startswith("'"):
        if not value.endswith("'") or len(value) < 2:
            raise ValueError(f"unclosed quote: {value}")
        return value[1:-1].replace("''", "'")
    if value.startswith("[") and value.endswith("]"):
        return [_scalar(item) for item in _split_flow(value[1:-1])]
    if value.startswith(PLAIN_START_FORBIDDEN):
        raise ValueError(f"YAML reads a plain value starting with {value[0]!r} as an alias, a tag or a block: quote it")
    if ": " in value or value.endswith(":"):
        raise ValueError(f"a plain value cannot hold ': ': quote it ({value})")
    value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
    return {"true": True, "false": False, "null": None, "~": None, "": None}.get(value, value)


def _split_flow(text: str) -> list[str]:
    items, current, quote = [], "", None
    for ch in text:
        if quote:
            current += ch
            quote = None if ch == quote else quote
        elif ch in "\"'":
            current += ch
            quote = ch
        elif ch == ",":
            items.append(current)
            current = ""
        else:
            current += ch
    if quote:
        raise ValueError("unclosed quote in a flow list")
    return [item for item in (i.strip() for i in items + [current]) if item]


def frontmatter(text: str) -> tuple[dict, str]:
    """(fields, body) of a Markdown file with YAML frontmatter. ValueError when there is none or it does not parse."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("no frontmatter: the file must start with a --- line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("frontmatter not closed by a --- line") from None
    fields, key = {}, None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s+-\s+(.*)$", line) or re.match(r"^-\s+(.*)$", line)
        if item:
            if key is None or not isinstance(fields.get(key), list):
                raise ValueError(f"a list item outside a list: {line}")
            fields[key].append(_scalar(item.group(1)))
            continue
        pair = re.match(r"^([A-Za-z][A-Za-z0-9_-]*):(?:\s+(.*))?$", line)
        if not pair:
            raise ValueError(f"not a `key: value` line: {line}")
        key, value = pair.group(1), (pair.group(2) or "").strip()
        if key in fields:
            raise ValueError(f"duplicate key: {key}")
        fields[key] = [] if value == "" else _scalar(value)
    return fields, "\n".join(lines[end + 1:])


def _glob_regex(pattern: str) -> str:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        elif pattern[i] == "{":
            close = pattern.index("}", i)
            out, i = out + "(?:" + "|".join(re.escape(part) for part in pattern[i + 1:close].split(",")) + ")", close + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return out


def path_glob_matches(pattern: str, path: str) -> bool:
    """A rule's `paths` pattern (relative to the project) against a relative path with / separators."""
    if pattern.startswith("/"):
        return re.fullmatch(_glob_regex(pattern[1:]), path) is not None
    if "/" not in pattern:  # "*.md": anywhere under the base directory
        return re.fullmatch(_glob_regex(pattern), path.rsplit("/", 1)[-1]) is not None
    return re.fullmatch(_glob_regex(pattern), path) is not None


def edit_rule_matches(pattern: str, path: str, deny: bool = True) -> bool:
    """An Edit(...) pattern against a path relative to the project, the session started at the project root."""
    if pattern.startswith(("//", "~/")):
        return False  # absolute or home patterns: not the project's relative paths in these tests
    anchored = pattern.startswith("/")
    body = pattern.lstrip("/").removeprefix("./")
    regex = _glob_regex(body)
    if body.endswith("/**"):
        regex = _glob_regex(body[:-3]) + "(?:/.*)?"
    elif not body.endswith("*"):
        regex += "(?:/.*)?"  # a pattern that matches a directory also matches the files under it
    depth_free = not anchored and ("/" not in body.rstrip("/*") or (deny and body.count("/") == 1 and body.endswith("/**")))
    if depth_free:
        regex = "(?:.*/)?" + regex
    return re.fullmatch(regex, path) is not None


def bash_rule_matches(rule: str, command: str) -> bool:
    """A Bash(...) specifier against one simple command, as written (no wrapper stripping here)."""
    if rule.endswith(":*"):
        rule = rule[:-2] + " *"
    regex = ".*".join(re.escape(part) for part in rule.split("*"))
    if rule.endswith(" *") and rule.count("*") == 1 and command == rule[:-2]:
        return True
    return re.fullmatch(regex, command, flags=re.DOTALL) is not None


def rules(settings: dict, kind: str, tool: str) -> list[str]:
    """The specifiers of the `kind` (allow, ask, deny) rules for `tool`; a bare tool name gives "*"."""
    found = []
    for rule in settings.get("permissions", {}).get(kind, []):
        match = re.fullmatch(rf"{tool}(?:\((.*)\))?", rule, flags=re.DOTALL)
        if match:
            found.append(match.group(1) if match.group(1) is not None else "*")
    return found


def imports(text: str) -> list[str]:
    """The @path imports of a CLAUDE.md, outside fenced blocks and code spans."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"`[^`\n]*`", "", text)
    return re.findall(r"(?:^|\s)@([^\s]+)", text)


def ci_command(script: str, root: Path) -> list[str]:
    """The argv of the `claude` call in a shell script: continuation lines joined, the part after `| claude` or a
    leading `claude` up to a redirection or `||`, `$(cat <file>)` read from `root`, `${VAR:-default}` -> default."""
    joined = re.sub(r"\\\r?\n", " ", script)
    for line in joined.splitlines():
        code = line.split(" #", 1)[0] if not line.lstrip().startswith("#") else ""
        match = re.search(r"(?:^|\|\s*)(claude\s.*)$", code.strip())
        if match:
            break
    else:
        raise ValueError("no claude command in the script")
    words = shlex.split(match.group(1), posix=True)
    argv = []
    for word in words:
        if word in (">", ">>", "||", "|", "&&", "2>", "2>&1") or word.startswith((">", "2>")):
            break
        cat = re.fullmatch(r"\$\(cat\s+([^)]+)\)", word)
        if cat:
            word = (root / cat.group(1).strip()).read_text(encoding="utf-8")
        word = re.sub(r"\$\{[A-Za-z_][A-Za-z0-9_]*:-([^}]*)\}", r"\1", word)
        argv.append(word)
    return argv


VALUE_OPTIONS = {"--output-format", "--json-schema", "--model", "--permission-mode", "--max-turns",
                 "--max-budget-usd", "--settings", "--setting-sources", "--append-system-prompt",
                 "--append-system-prompt-file", "--system-prompt", "--mcp-config", "--add-dir", "--agents",
                 "--fallback-model", "--input-format", "--resume", "--session-id", "--permission-prompts"}
LIST_OPTIONS = {"--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools", "--tools"}


def cli_options(argv: list[str]) -> dict[str, object]:
    """Options of a `claude` argv: flags -> True, value options -> str, list options -> list of tool names."""
    options, i = {}, 1
    while i < len(argv):
        word = argv[i]
        name, eq, inline = word.partition("=")
        if word in ("-p", "--print"):
            options["--print"] = True
        elif name in LIST_OPTIONS:
            values = [inline] if eq else []
            while not eq and i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                i += 1
                values.append(argv[i])
            options.setdefault(name.replace("allowed-tools", "allowedTools").replace("disallowed-tools",
                                                                                    "disallowedTools"), []).extend(
                tool.strip() for value in values for tool in re.split(r",(?![^(]*\))|\s+(?![^(]*\))", value)
                if tool.strip())
        elif name in VALUE_OPTIONS:
            if eq:
                options[name] = inline
            else:
                i += 1
                options[name] = argv[i] if i < len(argv) else None
        elif word.startswith("-"):
            options[name] = inline if eq else True
        else:
            options.setdefault("prompt", word)
        i += 1
    return options
