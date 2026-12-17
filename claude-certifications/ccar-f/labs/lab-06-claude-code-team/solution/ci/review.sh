#!/usr/bin/env bash
# CI review of a change to kestrel/: headless, read-only, capped, the same on every runner.
#   ci/review.sh [base-ref]          (default HEAD~1; needs ANTHROPIC_API_KEY and Claude Code)
# Fails (exit 1) when there is nothing to review (a bad ref, an empty diff): a review of nothing is not an approval.
# Keeps Claude Code's JSON result in a temporary file, then exits with ci/verdict.py's code: 0 only for "approve".
#
#   -p                          print mode: one run, no person at the keyboard
#   --bare                      no user CLAUDE.md, hooks, skills or MCP of whoever runs it: the same review everywhere
#   --output-format json        one JSON object: subtype, is_error, num_turns, total_cost_usd, structured_output
#   --json-schema               the verdict, checked against ci/review-schema.json
#   --allowedTools              read only; with --permission-mode dontAsk, any call that would prompt is denied
#                               (reads and the read-only command set still run, nothing can write)
#   --max-turns, --max-budget-usd   a run that loops stops, and costs at most this much
set -euo pipefail
cd "$(dirname "$0")/.."
diff="$(git diff "${1:-HEAD~1}" -- kestrel)" || { echo "review: no_review/bad_ref"; exit 1; }
[ -n "$diff" ] || { echo "review: no_review/empty_diff"; exit 1; }
result="$(mktemp)"
trap 'rm -f "$result"' EXIT
printf '%s\n' "$diff" | claude -p "$(cat ci/review-prompt.md)" \
  --bare \
  --output-format json \
  --json-schema "$(cat ci/review-schema.json)" \
  --model "${KESTREL_REVIEW_MODEL:-claude-haiku-5-5}" \
  --allowedTools "Read,Grep,Glob" \
  --permission-mode dontAsk \
  --max-turns 8 \
  --max-budget-usd 0.20 \
  --no-session-persistence > "$result" || true
# The job passes only if the reader printed "review: approved" AND exited 0: a $PYTHON that is `true` prints nothing.
code=0
out="$("${PYTHON:-python}" ci/verdict.py "$result")" || code=$?
printf '%s\n' "$out"
case "$out" in "review: approved"*) exit "$code" ;; esac
exit 1
