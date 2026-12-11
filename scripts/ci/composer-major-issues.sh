#!/usr/bin/env bash

#
# Create/update one bot-managed Composer major-upgrade issue per base branch.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/composer-major-issues.sh
#
# Inputs:
#   Reads build/composer-updates/majors.json and BASE_BRANCH, UPDATE_RUN_URL,
#   GH_TOKEN and GH_REPO from the workflow environment.
#
# Requirements:
#   gh and jq; errors fail the workflow.
#
# Effects:
#   Creates or refreshes one open marker-matched issue. Closed issues are not
#   reopened, and existing issues are never closed automatically.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/composer-updates.yml`.
#

set -euo pipefail

reports=build/composer-updates
branch_id=$(printf '%s' "$BASE_BRANCH" | sha256sum | cut -d ' ' -f1)
marker="<!-- composer-major-upgrades:$branch_id -->"
endpoint="repos/$GH_REPO/issues"

jq -e 'type == "array"' "$reports/majors.json" > /dev/null

gh api --paginate --slurp "$endpoint?state=open&per_page=100" > "$reports/issues.json"
jq -e 'type == "array" and all(.[]; type == "array")' "$reports/issues.json" > /dev/null
jq --arg marker "$marker" \
    '[.[][] | select(has("pull_request") | not) | select((.body // "") | contains($marker))]' \
    "$reports/issues.json" > "$reports/matches.json"

count=$(jq 'length' "$reports/matches.json")

if (( count > 1 )); then
    echo '::error::Multiple open Composer major tracking issues match this branch.' >&2
    exit 1
fi

if (( count == 0 )) && [[ $(jq 'length' "$reports/majors.json") == 0 ]]; then
    echo 'No major upgrades found; no tracking issue needed.'
    exit 0
fi

{
    printf '%s\n\n' "$marker"
    printf 'Automated Composer major-upgrade inventory for base branch <code>%s</code>.\n\n' \
        "$(jq -nr --arg branch "$BASE_BRANCH" '$branch | @html')"
    printf 'This body is refreshed by automation. Keep review notes in comments.\n\n'
    printf 'Latest discovery: %s\n\n' "$UPDATE_RUN_URL"
    printf 'These releases are not installed automatically. Platform requirements,\nconstraints and migration work still require review.\n\n'
    printf '**Review steps:**\n\n'
    printf '1. Check release notes, platform requirements and compatibility for each candidate.\n'
    printf '2. Plan and test upgrades separately; retain existing project customizations.\n'
    printf '3. Review the refreshed inventory before closing this issue. Keep notes in comments.\n\n'
    printf '**Major-upgrade candidates:**\n\n'

    if [[ $(jq 'length' "$reports/majors.json") == 0 ]]; then
        echo 'No outstanding stable major-upgrade candidates were found. Review before closing this issue.'
    else
        jq -r '.[] | "* [ ] <code>\(.package | @html)</code> in <code>\(.project | @html)</code>: " +
            "<code>\(.installed | @html)</code> &rarr; <code>\(.latest | @html)</code>"' "$reports/majors.json"
    fi
} > "$reports/major-issue.md"

jq -n --rawfile body "$reports/major-issue.md" \
    '{title: "Track Composer major upgrades", body: $body}' > "$reports/issue-payload.json"

if (( count == 1 )); then
    number=$(jq -er '.[0].number | select(type == "number" and . > 0 and floor == .)' "$reports/matches.json")
    gh api --method PATCH "$endpoint/$number" --input "$reports/issue-payload.json" > "$reports/issue-result.json"
else
    gh api --method POST "$endpoint" --input "$reports/issue-payload.json" > "$reports/issue-result.json"
fi

jq -er '.html_url | select(type == "string" and startswith("https://")) |
    "Major-upgrade tracking: " + .' "$reports/issue-result.json" >> "$GITHUB_STEP_SUMMARY"
