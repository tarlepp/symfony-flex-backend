#!/usr/bin/env bash

#
# Render a reusable GitHub Actions job-summary overview.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/ci-workflow-overview.sh FOOTER CHECK RESULT [CHECK RESULT ...]
#
# Environment:
#   Requires EVENT_NAME and PRIOR_STATUS. Callers may annotate a verified skip
#   as "skipped (expected)".
#
# Details:
#   Optional TARGET and OVERVIEW_TITLE customize the heading. Set
#   OVERVIEW_COLLAPSED=true for expandable job details, opened on attention.
#   PRIOR_STATUS is the job status before the overview, not each step outcome.
#   Writes Markdown to stdout for the calling workflow step to append.
#
# Callers:
#   Scripts:
#     - `scripts/ci/ci-job-overview.sh` renders core CI job summaries.
#     - `scripts/ci/standalone-workflow-steps.sh` renders standalone summaries.
#     - `scripts/ci/package-maintenance.sh` (Composer overview phase).
#     - `scripts/docker/image-update-overview.sh` renders image maintenance.
#

set -euo pipefail

# shellcheck source=scripts/ci/ci-gate-common.sh
source "$(dirname "${BASH_SOURCE[0]}")/ci-gate-common.sh"

if (( $# < 3 || $# % 2 == 0 )); then
    echo "Usage: $0 FOOTER CHECK RESULT [CHECK RESULT ...]" >&2
    exit 2
fi

footer=$1
shift

: "${EVENT_NAME:?EVENT_NAME is required}"
: "${PRIOR_STATUS:?PRIOR_STATUS is required}"

overview="✅ Reported checks match expectations"
attention=false
incomplete=false
attention_rows=()
other_rows=()

if [ "$PRIOR_STATUS" != success ]; then
    attention=true
fi

overview_args=("$@")

for ((index = 0; index < ${#overview_args[@]}; index += 2)); do
    label=${overview_args[index]}
    result=${overview_args[index + 1]}
    row_attention=false

    case "$label" in
        Analyzer)
            case "$result" in
                Psalm|PHPStan|"PHP Insights") ;;
                *) row_attention=true ;;
            esac
            ;;
        "Update finding")
            [ "$result" = current ] || row_attention=true
            ;;
        "Coveralls token"|"Sonar token")
            case "$result" in
                available|"not available") ;;
                *) row_attention=true ;;
            esac
            ;;
        "PR SARIF eligibility (same-repository PRs only)")
            case "$result" in
                eligible|"not eligible") ;;
                *) row_attention=true ;;
            esac
            ;;
        *)
            case "$result" in
                success|"skipped (expected)") ;;
                skipped) incomplete=true ;;
                *) row_attention=true ;;
            esac
            ;;
    esac

    row=$(printf '| %s | %s |' "$label" "$(ci_result_label "$result")")

    if [ "$row_attention" = true ]; then
        attention=true
        attention_rows+=("$row")
    else
        other_rows+=("$row")
    fi
done

if [ "$attention" = true ]; then
    overview="⚠️ Results need attention"
elif [ "$incomplete" = true ]; then
    overview="➖ Some checks did not run"
fi

if [ "${OVERVIEW_COLLAPSED:-false}" = true ]; then
    if [ "$attention" = true ]; then
        echo '<details open>'
    else
        echo '<details>'
    fi

    printf '<summary>%s' "${OVERVIEW_TITLE:-Workflow run overview}"

    if [ -n "${TARGET:-}" ]; then
        printf ' · %s' "$TARGET"
    fi

    printf ' · %s</summary>\n' "$overview"
else
    printf '## %s' "${OVERVIEW_TITLE:-Workflow run overview}"

    if [ -n "${TARGET:-}" ]; then
        printf ' · %s' "$TARGET"
    fi

    printf '\n\n%s\n' "$overview"
fi

echo
printf 'Event: %s' "$(ci_event_label "$EVENT_NAME")"

if [ -n "${TARGET:-}" ]; then
    printf ' · Image: %s' "$TARGET"
fi

printf ' · Status at summary time: **%s**\n\n' "$(ci_result_label "$PRIOR_STATUS")"
echo '| Check | Result |'
echo '| --- | --- |'

for row in "${attention_rows[@]}" "${other_rows[@]}"; do
    printf '%s\n' "$row"
done

echo
printf '%s\n' "$footer"

if [ "${OVERVIEW_COLLAPSED:-false}" = true ]; then
    printf '\n</details>\n'
fi
