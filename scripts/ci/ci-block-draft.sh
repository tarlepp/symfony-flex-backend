#!/usr/bin/env bash

#
# Fail required checks for draft pull requests.
#
# Usage:
#   From the repository root on the GitHub runner after checkout:
#     bash scripts/ci/ci-block-draft.sh {ci|dependency-review}
#
# Details:
#   Call only under the workflow's draft-PR condition. Failing rather than
#   skipping prevents GitHub from treating a draft's required check as passed.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/main.yml`.
#     - `.github/workflows/dependency-review.yml`.
#

set -euo pipefail

if (( $# != 1 )); then
    echo "Usage: $0 {ci|dependency-review}" >&2
    exit 2
fi

case "$1" in
    ci)
        echo "::error::Draft pull requests require fresh CI after being marked ready for review."
        ;;
    dependency-review)
        echo "::error::Draft pull requests require dependency review after being marked ready for review."
        ;;
    *)
        echo "Unknown draft check: $1" >&2
        exit 2
        ;;
esac

exit 1
