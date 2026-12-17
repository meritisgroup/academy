# ADR-007 — What Verdanne enforces centrally for Claude Code, and what the Safety Desk promises its sponsors

- **Status:** proposed
- **Date:** 2027-02-26 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Tomasz Wójcik (platform engineering), Soren Lund (security
  architect), Ngozi Adeyemi (DPO), Hamid Rahimi (FinOps). **Informed:** Oren Vale (Quillmoor Therapeutics), the 320
  developers.

## Context

<!-- The pilot's defaultMode: did it change anything, and which mode do the 320 machines start in (interactive, and
     under -p)? The CLAUDE.md line lost after compaction and the PHI extract read on 22 February; the review job on a contributor's fork without --bare on 19 February; Oren's draft
     statement of work. Two or three sentences. -->

## Requirements stated

<!-- PHI never reaches a Claude Code session (Ngozi, the BAA); a repository cannot change what a developer's session
     may do; a CI job on a checkout nobody at Verdanne wrote runs nothing from it; the statement of work promises
     only what Verdanne can measure and keep for five years. -->

## Options

<!-- Where each rule lives (CLAUDE.md, the project's .claude/settings.json, each developer's user settings, managed
     settings); how PHI is kept out (an instruction, a deny rule, a hook that lists the spellings it blocks, a hook
     that runs only what it understands, both, the machine); the deny rule's path form (`./` is relative to what?); how the CI job runs
     (claude -p as is, --setting-sources, --bare); how its output is used (parse the text, check structured_output
     against the schema); what the contract says about the model, determinism, citations and retention. -->

## Decision

<!-- The managed settings file and what it holds (rules, hook, onFailure and the Claude Code version it needs, and
     which switches you take or leave: allowManagedHooksOnly, allowManagedPermissionRulesOnly,
     disableBypassPermissionsMode, permissions.disableAutoMode); the hook's behaviour on input it cannot read; the CI command line and the checks before any step
     uses its output; the SOW clauses as rewritten, one line each. -->

## What rules each rejected option out

<!-- The documented fact or the observation for each: "defaultMode values auto and bypassPermissions don't take
     effect from project or local settings", and the built-in mode of an interactive session; an allow rule "can't carve an exception out of a deny rule"; exit 1 is
     a non-blocking error; "If you omit --bare, claude -p runs the hooks in a project's .claude/settings.json ...
     even in a folder you've never trusted"; "check that the field is present"; "not fully deterministic" at
     temperature 0; 60 days' notice and "not sooner than" dates; retention where required by law or flagged. -->

## Consequences

<!-- What each control costs (auto mode on 320 machines; a hook that refuses every command not on its list; a CI job that cannot use the repository's skills); who owns the managed file and the hook; what stays out
     of reach (Bash reading files by other means, a search from the project root) and what covers it; what was not
     verified live (no managed-settings file was installed). -->

## Review trigger

<!-- A new PHI location, a Claude Code release that changes a default (--bare becoming the default for -p), a
     deprecation notice for a model in the SOW, a new sponsor contract. -->
