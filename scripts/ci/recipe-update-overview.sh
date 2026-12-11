#!/usr/bin/env bash

#
# Publish the informational Symfony recipe maintenance overview.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/recipe-update-overview.sh
#
# Environment:
#   Reads BOOTSTRAP, RECIPES, PR_OUTCOME and GITHUB_STEP_SUMMARY.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/symfony-recipe-updates.yml`.
#

set -euo pipefail

bash scripts/ci/ci-workflow-overview.sh \
    'Recipe conflicts, skipped files and protected paths require manual review; final validation awaits normal PR CI.' \
    'Development container' "$BOOTSTRAP" \
    'Recipe updates' "$RECIPES" \
    'Recipe pull request' "$PR_OUTCOME" >> "$GITHUB_STEP_SUMMARY"
