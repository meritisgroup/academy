# ADR-006 — What goes where in the team's Claude Code set-up

- **Status:** proposed
- **Date:** 2027-01-19
- **Decider:** Priya Raman, head of digital, Kestrel Housing
- **Author:** you, Meritis architect

> The question Priya asked: "What goes where, so that a rule we never break cannot be broken, and the rest reaches
> every developer?"
> One page. Check it against `../../../adr-rubric.md`.

## Context

<!-- What happened in the week, in numbers: the generated file edited although CLAUDE.md said not to, the typo that
     blocked every edit and the stub that let them through, the deploy Claude started, the review that said
     "Not LGTM" with exit 0, the conventions on one machine, the token. Which Claude Code version, which model. -->

## Options considered

<!-- For each kind of instruction (a convention, a test-only rule, a workflow with side effects, a rule with zero
     exceptions, a credential, the CI review): the places it could live (user or project CLAUDE.md, an import, a
     path rule, a skill, a permission rule, a hook, managed settings, the sandbox, the environment). For each: who
     it reaches, whether the model can ignore it, what it costs in context, how it fails. -->

## Decision

<!-- A table: instruction -> where it lives -> what enforces it. The deny rules, the guard's reasons and what it
     does when it fails, the Stop hook's loop breaker, the skill flag, every flag of the CI line and what makes the
     job red. Someone should be able to check it against .claude/settings.json and hooks/. -->

## Consequences

<!-- What a developer sees differently. What the guard still cannot see (what a program does once it runs). What a
     person must still do (approve a deploy, rotate the token). -->

## How we will know it was wrong

<!-- Signals that can be counted, with a threshold and a date. -->
