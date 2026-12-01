#!/usr/bin/env bash

#
# Select optional external reporting and upload Coveralls results.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/ci-reporting.sh PHASE
#
# Details:
#   Phases: select and coveralls. Selection writes token availability and the
#   enabled flag to GITHUB_OUTPUT without exposing token values. Uploads run in
#   the existing CI PHP container; this helper does not start services.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/main.yml`.
#

set -euo pipefail

if (( $# != 1 )); then
    echo "Usage: $0 PHASE" >&2
    exit 2
fi

case "$1" in
    select)
        if [[ -n "$COVERALLS_REPO_TOKEN" ]]; then
            echo "coveralls=available" >> "$GITHUB_OUTPUT"
        else
            echo "coveralls=not available" >> "$GITHUB_OUTPUT"
        fi

        if [[ -n "$SONAR_TOKEN" ]]; then
            echo "sonar=available" >> "$GITHUB_OUTPUT"
        else
            echo "sonar=not available" >> "$GITHUB_OUTPUT"
        fi

        if [[ -n "$COVERALLS_REPO_TOKEN" || -n "$SONAR_TOKEN" ]]; then
            echo "enabled=true" >> "$GITHUB_OUTPUT"
        else
            echo "enabled=false" >> "$GITHUB_OUTPUT"
            echo "External reporting skipped: neither upload token is available." >> "$GITHUB_STEP_SUMMARY"
        fi
        ;;
    coveralls)
        docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T \
            --env GITHUB_TOKEN --env COVERALLS_REPO_TOKEN --env COVERALLS_RUN_LOCALLY \
            --env GITHUB_ACTIONS --env GITHUB_EVENT_NAME --env GITHUB_REF --env GITHUB_RUN_ID \
            php php ./tools/06_php-coveralls/vendor/bin/php-coveralls -v
        ;;
    *)
        echo "Unknown CI phase: $1" >&2
        exit 2
        ;;
esac
