# ADR-005 — How the board's research is coordinated, and how every figure keeps its source

- **Status:** proposed
- **Date:** 2027-01-14
- **Decider:** Priya Raman, head of digital, Kestrel Housing
- **Author:** you, Meritis architect

> The question Priya asked: "The board wants a damp-and-mould report every week from now on. Which agents run for
> which question, what does each one know, what happens when a source fails, and how does the board see which
> source said what?"
> One page. Check it against `../../../adr-rubric.md`.

## Context

<!-- What Ravi's spike did on 14 January, in numbers: calls for the Eastmoor count, what became of the 18 %, what
     the report said about the inspections when they timed out. The four sources, their dates and how each was
     measured. How often the report runs, and who reads it. -->

## Options considered

<!-- At least: a fixed pipeline (every subagent, every time) vs a plan per question (rules, or a model call);
     briefs that carry the question only vs complete briefs; sequential vs parallel subagents; failures swallowed,
     retried everywhere, or retried locally once then reported; your own coordinator on the Messages API vs Agent
     SDK subagents (AgentDefinition, the Agent tool in allowedTools) vs Managed Agents' multiagent sessions vs
     Claude Code. For each: what it guarantees, what it costs, how it fails. -->

## Decision

<!-- Which subagents run for which questions, and who decides (code or model). The five fields of a brief and the
     source partition. What runs in parallel. Which failure types are retried, how many times, and what reaches
     the coordinator otherwise. What a finding must carry to enter the report. What happens to two figures that
     disagree. When a follow-up is sent. Someone should be able to check it in kestrel/research.py. -->

## Consequences

<!-- What the board reads differently. What the rules-based plan cannot do (a question no rule matches). What the
     coordinator still cannot check (a figure copied wrong from a record it does cite). -->

## How we will know it was wrong

<!-- Signals that can be counted, with a threshold and a date. -->
