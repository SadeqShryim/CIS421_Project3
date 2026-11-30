#!/usr/bin/env bash
# Secret scanning with gitleaks (run in Docker, nothing to install).
#   bash scripts/gitleaks.sh            scan staged changes (used by the pre-commit hook)
#   bash scripts/gitleaks.sh history    scan the full git history
#   bash scripts/gitleaks.sh tree       scan tracked files in the working tree
# Exit code 1 means a leak was found.
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
cd "$(git rev-parse --show-toplevel)"
IMAGE=zricethezav/gitleaks:v8.30.1

case "${1:-staged}" in
  staged)
    git diff --cached --no-color --no-textconv | docker run -i --rm "$IMAGE" stdin --no-banner --redact
    ;;
  history)
    common="$(cd "$(git rev-parse --git-common-dir)/.." && pwd -W 2>/dev/null || cd "$(git rev-parse --git-common-dir)/.." && pwd)"
    docker run --rm -v "$common:/repo" "$IMAGE" git /repo --no-banner --redact
    ;;
  tree)
    git ls-files -z | xargs -0 cat | docker run -i --rm "$IMAGE" stdin --no-banner --redact
    ;;
  *)
    echo "usage: $0 [staged|history|tree]" >&2; exit 2 ;;
esac
