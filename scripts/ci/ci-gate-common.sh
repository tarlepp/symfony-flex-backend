#!/usr/bin/env bash

#
# Provide shared result labels, presentation, and predicates for CI scripts.
#
# Usage:
#   Source from a prerequisite gate, final-result gate, or job overview.
#
# Details:
#   Callers compare expected selections and actual job results; failures are
#   reported as GitHub Actions error annotations. Display labels do not change
#   the raw inputs used for validation.
#
# Callers:
#   Scripts:
#     - `scripts/ci/ci-prerequisite-gate.sh` sources the shared predicates.
#     - `scripts/ci/ci-result-gate.sh` sources the shared predicates.
#     - `scripts/ci/ci-workflow-overview.sh` sources the display labels.
#

ci_result_label() {
    case "$1" in
        success) printf 'Passed' ;;
        failure) printf 'Failed' ;;
        cancelled) printf 'Cancelled' ;;
        skipped) printf 'Skipped' ;;
        "skipped (expected)") printf 'Skipped (expected)' ;;
        independent) printf 'Informational' ;;
        current) printf 'Up to date' ;;
        "updates available") printf 'Updates available' ;;
        incomplete) printf 'Incomplete' ;;
        available) printf 'Available' ;;
        "not available"|unavailable) printf 'Not available' ;;
        eligible) printf 'Eligible' ;;
        "not eligible") printf 'Not eligible' ;;
        "") printf 'Not reported' ;;
        *) printf '%s' "$1" ;;
    esac
}

ci_event_label() {
    case "$1" in
        pull_request) printf 'Pull request' ;;
        push) printf 'Push' ;;
        schedule) printf 'Scheduled run' ;;
        workflow_dispatch) printf 'Manual run' ;;
        workflow_run) printf 'Workflow completion' ;;
        merge_group) printf 'Merge queue' ;;
        *) printf '%s' "$1" ;;
    esac
}

gate_row() {
    local name=$1 result=$2 reason=$3 format=$4

    if [ "$format" = log ]; then
        printf '  %-12s %s\n' "$(ci_result_label "$result")" "$name"

        if [ "$reason" != "Completed successfully." ]; then
            printf '    %s\n' "$reason"
        fi
    else
        printf '| %s | %s | %s |\n' "$name" "$(ci_result_label "$result")" "$reason"
    fi
}

gate_error() {
    local message=$1

    message=${message//'%'/'%25'}
    message=${message//$'\r'/'%0D'}
    message=${message//$'\n'/'%0A'}
    printf '::error::%s\n' "$message" >&2
}

expect_result() {
    local check=$1 expected=$2 actual=$3

    if [ "$actual" != "$expected" ]; then
        gate_error "$check: expected result '$expected', got '$actual'."
        return 1
    fi
}

expect_selected() {
    local check=$1 selected=$2 result=$3

    case "$selected" in
        true) expect_result "$check" success "$result" ;;
        false) expect_result "$check" skipped "$result" ;;
        *)
            gate_error "$check: expected selection 'true' or 'false', got '$selected' (job result '$result')."
            return 1
            ;;
    esac
}
