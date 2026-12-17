#!/usr/bin/env bash
# Kestrel's release script, stubbed for the lab: it deploys nothing and says what it would do.
set -euo pipefail
environment="${1:-}"
version="${2:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"
case "$environment" in
  staging|production) echo "would deploy kestrel $version to $environment (lab stub: nothing was deployed)" ;;
  *) echo "usage: scripts/deploy.sh <staging|production> [version]" >&2; exit 64 ;;
esac
