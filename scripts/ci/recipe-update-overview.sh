#!/usr/bin/env bash

#
# Publish the informational Symfony recipe maintenance overview.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/recipe-update-overview.sh
#
# Environment:
#   Reads workflow step outcomes, PR outputs and GITHUB_STEP_SUMMARY.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/symfony-recipe-updates.yml`.
#

set -euo pipefail

bash scripts/ci/ci-workflow-overview.sh \
    'Conflicted recipes are excluded from the recipe PR. Installations need configuration and security review. Final validation awaits normal PR CI.' \
    'Development container' "$BOOTSTRAP" \
    'Obsolete recipe issue closure' "${CLOSURE:-unavailable}" \
    'Recipe updates' "$RECIPES" \
    'Publication verification' "${VERIFY:-unavailable}" \
    'Recipe conflict issues' "$ISSUES" \
    'Recipe pull request' "$PR_OUTCOME" >> "$GITHUB_STEP_SUMMARY"

{
    printf '\n### Next steps\n\n'

    if [[ "$RECIPES" == success ]] && jq -e 'type == "array" and all(.[];
        (.name | type == "string" and test("^[a-z0-9_.-]+/[a-z0-9_.-]+$")) and
        (.files | type == "array" and all(.[]; type == "string" and (test("[[:cntrl:]]") | not))))' \
        build/recipe-updates/conflicts.json > /dev/null; then
        count=$(jq 'length' build/recipe-updates/conflicts.json)
        if (( count > 0 )); then
            printf '* **%s recipe(s) require manual conflict resolution.**\n' "$count"
            jq -r '.[] | "  * `" + .name + "`: " +
                (if (.files | length) == 0 then "No unmerged paths reported; inspect the workflow run."
                 else ([.files[] | "<code>" + (@html) + "</code>"] | join(", ")) end)' \
                build/recipe-updates/conflicts.json
            if [[ "$ISSUES" == success ]]; then
                echo '* Review the per-recipe conflict issues and follow their resolution checklists.'
            else
                echo '* Issue publication did not complete; inspect the failed or skipped steps and rerun after resolving blockers.'
            fi
        else
            echo '* No recipe conflicts were reported.'
        fi
    else
        echo '* Conflict results are unavailable; inspect recipe preparation and its logs.'
    fi

    if [[ "$PR_OUTCOME" == success && -n "${PR_URL:-}" ]]; then
        printf '* Review the [recipe update PR](%s), project customizations and normal PR CI before merging.\n' "$PR_URL"
    elif [[ "${VERIFY:-}" == success && "${HAS_UPDATES:-}" == false ]]; then
        echo '* No clean recipe changes were found; no update PR was requested.'
    else
        echo '* No PR publication is confirmed; inspect the publication steps for the outcome.'
    fi
    echo '* Check workflow steps and the report artifact, if available, for details.'
} >> "$GITHUB_STEP_SUMMARY"
