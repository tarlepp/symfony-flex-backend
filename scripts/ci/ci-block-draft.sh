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
        message="Draft pull requests require fresh CI after being marked ready for review."
        ;;
    dependency-review)
        message="Draft pull requests require dependency review after being marked ready for review."
        ;;
    *)
        echo "Unknown draft check: $1" >&2
        exit 2
        ;;
esac

echo "Validation is paused because this pull request is a draft."
echo "Next step: when this PR is next in line, choose Ready for review to start fresh checks."
echo "Keep it draft while work or parent pull requests are pending."
printf '::error::%s\n' "$message"

if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
        echo "## Validation paused for a draft pull request"
        echo
        echo "This required check is intentionally failing, not passing or being skipped."
        echo "Keep the PR draft while work or parent pull requests are pending."
        echo "When the PR is next in line, choose **Ready for review** to start fresh validation."
    } >> "$GITHUB_STEP_SUMMARY" || echo "::warning::Could not write the draft validation summary."
fi

exit 1
