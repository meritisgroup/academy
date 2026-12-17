# Lab 7 — ADR-007 and memo self-check

Score your ADR and your memo before you open `solution/adr/`. One point per criterion that a colleague could verify
by reading them alone. 6 of 8 or more: ready for Astrid's signature, and for Oren's.

| # | Criterion | Observable in the ADR or the memo |
|---|---|---|
| 1 | Each rule lives where it holds | Which rules go in managed settings, which in user settings, which nowhere; the documented fact that makes the pilot's project `defaultMode` inert, and the mode an interactive session starts in anyway (auto since 2.1.283; `claude -p` starts in `default`). |
| 2 | PHI is kept out by structure, twice | The deny rules for Read and Edit (anchored with `//**/`, not `./`, which is relative to the current directory) and the hook, what each covers that the other does not, why the hook runs only what it understands (an allowlist, not a list of spellings), and the cases neither covers with the control that does (the machine). |
| 3 | The hook fails closed | Exit 2 to block; `onFailure: block` (Claude Code 2.1.295 or later) for its own crash or timeout; what it does with input it cannot read and with a tool it does not know; where it is installed on Linux and on Windows and who can change it; what makes a registered hook not enforce (`async`, `if`, a path anyone can write). |
| 4 | Every managed-only switch is chosen, not copied | For `allowManagedPermissionRulesOnly`, `allowManagedHooksOnly`, `disableBypassPermissionsMode` and `permissions.disableAutoMode`: taken or left, with what each would cost the teams. |
| 5 | CI runs nothing from the checkout | `--bare --setting-sources user` by default and who may drop them; what `-p` loads from an untrusted folder without each (hooks, `.mcp.json`, the project's `env`); the budget and the tools allowed. |
| 6 | CI output is checked before use | `structured_output` present, a successful result, the schema checked again, MCP configuration errors read although the exit code is 0; the text never parsed instead. |
| 7 | The contract promises what is measured | Each rewritten clause with the fact and the date that rules out the original; what stays unchanged and why; the plan for a model retirement, with an owner. |
| 8 | Live and not live are told apart | What was seen on the live CLI (version, date) and what was not, starting with the managed-settings file itself. |

## A worked "good" excerpt

> **Hook failure.** `phi_guard.py` exits 2 to block, the only code that blocks a PreToolUse call; input it cannot
> read (no JSON, no `tool_input`, a `$'...'` command) is a block too. A crash or a timeout is the hook's own failure,
> which Claude Code treats as non-blocking unless the hook is registered with `"onFailure": "block"`: on 17 Dec 2026
> (Claude Code 2.1.351) a crashing hook let the PHI file be read, and the same hook with `onFailure: block` stopped
> it. The file is installed in `/opt/verdanne/claude/` (Linux, macOS) or `C:\Program Files\ClaudeCode\verdanne\`
> (Windows, next to the managed file Claude Code reads there), writable by administrators only (the default of both
> folders; `C:\ProgramData` is not), and `check_managed` fails the deployment if a tool is not matched, the hook
> is not the exact guard command, or `onFailure` is not exactly `block`.

What makes it good: the exit code and why, the failure of the guard itself, a live observation with its date and
version, where the guard lives and what checks it. What would make it weak: "Claude is instructed never to read
data/phi, and a hook double-checks."
