---
name: deploy
description: Deploys the kestrel assistant to staging or production with the release script, after the checks pass.
argument-hint: "<staging|production> [version]"
disable-model-invocation: true
allowed-tools: Bash(./scripts/deploy.sh *)
---

Deploy kestrel to: $ARGUMENTS

1. If no environment was given, or it is not `staging` or `production`, stop and ask which one.
2. Run `uv run pytest`. If anything is red, stop and report: nothing is deployed with red checks.
3. Run `./scripts/deploy.sh $ARGUMENTS` and report its output word for word.
4. For production, remind the person who started this that the repairs desk must be told (Tomás's team).
