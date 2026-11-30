#!/usr/bin/env bash

#
# Append CI command output or analyzer reports to the job summary.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/ci-statistics-summary.sh run TITLE COMMAND [ARG ...]
#     bash scripts/ci/ci-statistics-summary.sh {file|versions|insights} TITLE PATH
#
# Details:
#   Requires GITHUB_STEP_SUMMARY. Run mode preserves the command status and
#   marks captured output incomplete on failure. Set STATISTICS_COLLAPSED=true
#   to collapse successful output and expand failed commands. For file mode,
#   STATISTICS_SOURCE_STATUS records the producing step's outcome.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/main.yml` statistics, analyzer, and report jobs.
#   Scripts:
#     - `scripts/ci/ci-workflow-steps.sh` renders versions and PR statistics.
#

set -euo pipefail

if (( $# < 3 )); then
    echo "Usage: $0 run TITLE COMMAND [ARG ...] | {file|versions|insights} TITLE PATH" >&2
    exit 2
fi

mode=$1
title=$2
shift 2
: "${GITHUB_STEP_SUMMARY:?GITHUB_STEP_SUMMARY is required}"

filter_tool_versions() {
    awk '
        /^  PHP [0-9].*\(cli\)/ { sub(/^ +/, ""); print; php++ }
        /^  Symfony: / { sub(/^ +/, ""); print; symfony++ }
        /^    Composer version / { sub(/^ +/, ""); print; composer++ }
        /^      phpunit\/phpunit: / { sub(/^ +/, ""); print; phpunit++ }

        END {
            if (php != 1 || symfony != 1 || composer != 1 || phpunit != 1) {
                exit 1
            }
        }
    ' "$1"
}

filter_insights_scores() {
    awk '
        /^\[(CODE|COMPLEXITY|ARCHITECTURE|MISC)\] / { print; count[$1]++ }

        END {
            if (count["[CODE]"] != 1 || count["[COMPLEXITY]"] != 1 ||
                count["[ARCHITECTURE]"] != 1 || count["[MISC]"] != 1) {
                exit 1
            }
        }
    ' "$1"
}

status=0
source_status=${STATISTICS_SOURCE_STATUS:-}

if [ -n "$source_status" ] && {
    [ "$mode" != file ] || { [ "$source_status" != success ] && [ "$source_status" != failure ]; }
}; then
    echo "Invalid statistics source status." >&2
    exit 2
fi

case "$mode" in
    run)
        output=$(mktemp)
        trap 'rm -f "$output"' EXIT

        if COLOR=never NATIVE_COLOR=never NO_COLOR=1 "$@" | tee "$output"; then
            :
        else
            status=$?
        fi
        ;;
    file|versions|insights)
        if (( $# != 1 )) || [ ! -f "$1" ]; then
            echo "Statistics output file is missing or invalid." >&2
            exit 2
        fi

        output=$1

        if [ "$mode" != file ]; then
            filtered=$(mktemp)
            trap 'rm -f "$filtered"' EXIT

            if [ "$mode" = versions ]; then
                filter_tool_versions "$output" > "$filtered" || {
                    echo "Could not identify all selected tool versions." >&2
                    exit 1
                }
            else
                filter_insights_scores "$output" > "$filtered" || {
                    echo "Could not identify all PHP Insights scores." >&2
                    exit 1
                }
            fi

            output=$filtered
        fi
        ;;
    *)
        echo "Unknown statistics summary mode: $mode" >&2
        exit 2
        ;;
esac

{
    if [ "${STATISTICS_COLLAPSED:-false}" = true ]; then
        if (( status != 0 )) || [ "$source_status" = failure ]; then
            printf '<details open>\n<summary>%s · failed</summary>\n\n' "$title"
        else
            printf '<details>\n<summary>%s</summary>\n\n' "$title"
        fi
    else
        printf '## %s\n\n' "$title"
    fi

    if (( status != 0 )); then
        printf '**Command failed (exit %s); output may be incomplete.**\n\n' "$status"
    elif [ "$source_status" = failure ]; then
        printf '**Producing step failed; output may be incomplete.**\n\n'
    fi

    sed 's/^/    /' "$output"
    printf '\n\n'

    if [ "${STATISTICS_COLLAPSED:-false}" = true ]; then
        printf '</details>\n'
    fi
} >> "$GITHUB_STEP_SUMMARY"

exit "$status"
