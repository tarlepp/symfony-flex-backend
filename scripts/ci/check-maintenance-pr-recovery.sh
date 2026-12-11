#!/usr/bin/env bash

#
# Select failed CI runs that should refresh a generated maintenance PR.
#
# Usage:
#   From the repository root in an owning workflow:
#     bash scripts/ci/check-maintenance-pr-recovery.sh
#
# Inputs:
#   GITHUB_REPOSITORY
#   GITHUB_OUTPUT
#   BASE_BRANCH
#   RECOVERY_BRANCH_PATTERN
#   WORKFLOW_RUN_ID
#   WORKFLOW_RUN_EVENT
#   WORKFLOW_RUN_CONCLUSION
#   WORKFLOW_RUN_HEAD_BRANCH
#   WORKFLOW_RUN_HEAD_REPOSITORY
#   WORKFLOW_RUN_PR_NUMBER
#
# Details:
#   Only failed PR CI for an open, same-repository, bot-created maintenance PR
#   targeting the selected base branch requests recovery. Callers check out
#   trusted base-branch code; this helper never checks out PR code.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/docker-image-updates.yml`.
#     - `.github/workflows/composer-updates.yml`.
#     - `.github/workflows/cve-remediation.yml`.
#

set -euo pipefail

: "${GITHUB_OUTPUT:?GITHUB_OUTPUT is required}"

write_repair_output() {
    printf 'repair=%s\n' "$1" >> "$GITHUB_OUTPUT"

    if [[ "$1" == true ]]; then
        printf 'branch=%s\n' "$WORKFLOW_RUN_HEAD_BRANCH" >> "$GITHUB_OUTPUT"
    fi
}

if [[ "${WORKFLOW_RUN_EVENT:-}" != pull_request ]] \
    || [[ "${WORKFLOW_RUN_CONCLUSION:-}" != failure ]] \
    || [[ "${WORKFLOW_RUN_HEAD_REPOSITORY:-}" != "${GITHUB_REPOSITORY:-}" ]] \
    || [[ ! "${WORKFLOW_RUN_HEAD_BRANCH:-}" =~ ${RECOVERY_BRANCH_PATTERN:?RECOVERY_BRANCH_PATTERN is required} ]] \
    || [[ ! "${WORKFLOW_RUN_ID:-}" =~ ^[0-9]+$ ]] \
    || [[ ! "${WORKFLOW_RUN_PR_NUMBER:-}" =~ ^[0-9]+$ ]]; then
    write_repair_output false
    exit 0
fi

for command_name in gh jq; do
    if ! command -v "$command_name" > /dev/null 2>&1; then
        printf 'Required command not found: %s\n' "$command_name" >&2
        exit 69
    fi
done

pull_request="$(gh api "repos/${GITHUB_REPOSITORY}/pulls/${WORKFLOW_RUN_PR_NUMBER}")"

if ! jq -e '
    type == "object"
    and (.state | type == "string")
    and (.user.type | type == "string")
    and (.head.ref | type == "string")
    and (.head.repo.full_name | type == "string")
    and (.base.ref | type == "string")
' <<< "$pull_request" > /dev/null; then
    printf 'Pull request response does not match the expected shape\n' >&2
    exit 1
fi

if ! jq -e \
    --arg repository "$GITHUB_REPOSITORY" \
    --arg branch "$WORKFLOW_RUN_HEAD_BRANCH" \
    --arg base "$BASE_BRANCH" \
    '
        .state == "open"
        and .user.type == "Bot"
        and .head.ref == $branch
        and .head.repo.full_name == $repository
        and .base.ref == $base
    ' <<< "$pull_request" > /dev/null; then
    write_repair_output false
    exit 0
fi

write_repair_output true
