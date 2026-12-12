#!/usr/bin/env bash

#
# Select default-branch push CI completions that need Docker maintenance.
#
# Environment:
#   GH_TOKEN authorizes read-only GitHub Actions queries. GITHUB_REPOSITORY,
#   BASE_BRANCH and WORKFLOW_RUN_{EVENT,CONCLUSION,HEAD_BRANCH,HEAD_REPOSITORY}
#   describe the trusted repository and triggering CI run. GITHUB_OUTPUT receives
#   due=true only without successful image maintenance in the last 12 hours.
#
# Details:
#   Run this control-plane helper on the Docker host from the repository root.
#   Inspect successful image update jobs, not skipped recovery or readiness jobs.
#   API failures and malformed responses fail instead of suppressing maintenance.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/docker-image-updates.yml`.
#

set -euo pipefail

: "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
: "${BASE_BRANCH:?BASE_BRANCH is required}"
: "${GITHUB_OUTPUT:?GITHUB_OUTPUT is required}"

if [[ "${WORKFLOW_RUN_EVENT:-}" != push ||
      "${WORKFLOW_RUN_CONCLUSION:-}" != success ||
      "${WORKFLOW_RUN_HEAD_BRANCH:-}" != "$BASE_BRANCH" ||
      "${WORKFLOW_RUN_HEAD_REPOSITORY:-}" != "$GITHUB_REPOSITORY" ]]; then
    echo 'due=false' >> "$GITHUB_OUTPUT"
    echo 'Docker maintenance fallback does not apply to this CI event.'
    exit 0
fi

cutoff=$(date -u -d '12 hours ago' +%Y-%m-%dT%H:%M:%SZ)
runs=$(gh api --paginate --method GET \
    "repos/$GITHUB_REPOSITORY/actions/workflows/docker-image-updates.yml/runs" \
    -f branch="$BASE_BRANCH" -f status=success -f per_page=100 | jq -s '.')

if ! jq -e '
    type == "array" and length > 0 and all(.[];
        (.workflow_runs | type == "array") and all(.workflow_runs[];
            (.id | type == "number") and (.event | type == "string")
            and (.head_branch | type == "string")
            and (.head_repository.full_name | type == "string")
            and (.updated_at | fromdateiso8601 | type == "number")
            and (.conclusion | type == "string")))
' <<< "$runs" > /dev/null; then
    echo '::error::Unexpected Docker maintenance workflow history response.' >&2
    exit 1
fi

candidates=$(jq -r --arg cutoff "$cutoff" --arg base "$BASE_BRANCH" \
    --arg repository "$GITHUB_REPOSITORY" '
    .[].workflow_runs[]
    | select(.conclusion == "success" and .head_branch == $base
        and .head_repository.full_name == $repository and .updated_at >= $cutoff)
    | .id
' <<< "$runs")

while IFS= read -r run_id; do
    [[ -n "$run_id" ]] || continue
    jobs=$(gh api --paginate \
        "repos/$GITHUB_REPOSITORY/actions/runs/$run_id/jobs?per_page=100" | jq -s '.')

    if ! jq -e '
        type == "array" and length > 0 and all(.[];
            (.jobs | type == "array") and all(.jobs[];
                (.name | type == "string")
                and (.conclusion == null or (.conclusion | type == "string"))
                and (.completed_at == null or
                    (.completed_at | fromdateiso8601 | type == "number"))))
    ' <<< "$jobs" > /dev/null; then
        echo '::error::Unexpected Docker maintenance job history response.' >&2
        exit 1
    fi

    if jq -e --arg cutoff "$cutoff" '
        any(.[].jobs[];
            .name == "Update Docker image versions and digests"
            and .conclusion == "success"
            and .completed_at != null and .completed_at > $cutoff)
    ' <<< "$jobs" > /dev/null; then
        echo 'due=false' >> "$GITHUB_OUTPUT"
        printf 'Docker maintenance succeeded within 12 hours in run %s; fallback skipped.\n' "$run_id"
        exit 0
    fi
done <<< "$candidates"

echo 'due=true' >> "$GITHUB_OUTPUT"
echo 'No successful Docker image update job in the last 12 hours; fallback selected.'
