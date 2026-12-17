#!/usr/bin/env bash
# CI review of a change to kestrel/: headless, read-only, capped, the same on every runner.
#   ci/review.sh [base-ref]          (default HEAD~1; needs ANTHROPIC_API_KEY and Claude Code)
# Keeps Claude Code's JSON result in a temporary file, then exits with ci/verdict.py's code: 0 only for "approve".
#
#   -p                          print mode: one run, no person at the keyboard
#   --bare                      no user CLAUDE.md, hooks, skills or MCP of whoever runs it: the same review everywhere
#   --output-format json        one JSON object: subtype, is_error, num_turns, total_cost_usd, structured_output
#   --json-schema               the verdict, checked against ci/review-schema.json
#   --allowedTools              read only; with --permission-mode dontAsk, anything else is denied, nobody is asked
#   --max-turns, --max-budget-usd   a run that loops stops, and costs at most this much
set -euo pipefail
cd "$(dirname "$0")/.."
result="$(mktemp)"
git diff "${1:-HEAD~1}" -- kestrel | claude -p "$(cat ci/review-prompt.md)" \
  --bare \
  --output-format json \
  --json-schema "$(cat ci/review-schema.json)" \
  --model "${KESTREL_REVIEW_MODEL:-claude-haiku-5-5}" \
  --allowedTools "Read,Grep,Glob" \
  --permission-mode dontAsk \
  --max-turns 8 \
  --max-budget-usd 0.20 \
  --no-session-persistence > "$result" || true
python ci/verdict.py "$result"
