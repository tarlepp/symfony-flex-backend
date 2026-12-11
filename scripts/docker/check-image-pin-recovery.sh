#!/usr/bin/env bash

#
# Select CI failures that should trigger Docker image pin recovery.
#
# Usage:
#   From the repository root in `.github/workflows/docker-image-updates.yml`:
#     bash scripts/docker/check-image-pin-recovery.sh
#
# Inputs:
#   GITHUB_REPOSITORY, GITHUB_OUTPUT, BASE_BRANCH, WORKFLOW_RUN_ID,
#   WORKFLOW_RUN_EVENT, WORKFLOW_RUN_CONCLUSION, WORKFLOW_RUN_HEAD_BRANCH,
#   WORKFLOW_RUN_HEAD_REPOSITORY and WORKFLOW_RUN_PR_NUMBER
#
# Details:
#   Only failed pin verification on an open, same-repository Docker image
#   maintenance PR created by a bot requests recovery. The updater later checks
#   out the trusted base branch; this helper never checks out PR code.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/docker-image-updates.yml`.
#

set -euo pipefail

: "${GITHUB_OUTPUT:?GITHUB_OUTPUT is required}"

write_repair_output() {
    printf 'repair=%s\n' "$1" >> "$GITHUB_OUTPUT"
}

if [[ "${WORKFLOW_RUN_EVENT:-}" != pull_request ]] \
    || [[ "${WORKFLOW_RUN_CONCLUSION:-}" != failure ]] \
    || [[ "${WORKFLOW_RUN_HEAD_REPOSITORY:-}" != "${GITHUB_REPOSITORY:-}" ]] \
    || [[ ! "${WORKFLOW_RUN_HEAD_BRANCH:-}" =~ ^chore\(docker\)/image-updates-[a-f0-9]{16}$ ]] \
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

jobs="$(gh api "repos/${GITHUB_REPOSITORY}/actions/runs/${WORKFLOW_RUN_ID}/jobs?per_page=100")"

if ! jq -e '
    (.jobs | type == "array")
    and all(.jobs[]; (.name | type == "string") and (.conclusion == null or (.conclusion | type == "string")))
' <<< "$jobs" > /dev/null; then
    printf 'Workflow run jobs response does not match the expected shape\n' >&2
    exit 1
fi

repair=false

if jq -e \
    --arg name 'Verify Docker base image pins (multi-platform)' \
    'any(.jobs[]; .name == $name and .conclusion == "failure")' \
    <<< "$jobs" > /dev/null; then
    repair=true
fi

write_repair_output "$repair"
