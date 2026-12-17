#!/usr/bin/env bash
# CI review of the last change to kestrel/ (Ravi, 12 January). Runs in the merge-request pipeline.
# TODO step 5: headless, read-only, capped, a verdict as JSON, and a job that fails when there is no approval.
cd "$(dirname "$0")/.."
git diff "${1:-HEAD~1}" -- kestrel | claude "Review this change to kestrel against CLAUDE.md. Say LGTM if it is fine, otherwise list the problems."
