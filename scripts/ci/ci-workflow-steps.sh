#!/usr/bin/env bash

#
# Run grouped core CI tooling, statistics, and report preparation steps.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/ci-workflow-steps.sh PHASE
#
# Details:
#   Phases: tooling, audit-lockfiles, versions, pr-changes, metrics and phploc.
#   Workflow steps supply their existing environment variables. Project commands
#   use the existing CI PHP container; this helper does not start services.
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
    tooling)
        bash scripts/make/make.sh test-command-output
        docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T php \
            python3 scripts/checks/tests/check-workflow-tool-updates-test.py
        bash scripts/make/make.sh lint-python
        ;;
    audit-lockfiles)
        docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T \
            php python3 scripts/docker/cve-remediation.py audit
        ;;
    versions)
        bash scripts/make/make.sh tool-versions | tee "$RUNNER_TEMP/tool-versions.txt"
        bash scripts/ci/ci-statistics-summary.sh versions 'Tool versions' "$RUNNER_TEMP/tool-versions.txt"
        ;;
    pr-changes)
        bash scripts/ci/ci-statistics-summary.sh run 'PR changes by area' \
            docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T php \
            python3 scripts/reports/project-stats.py --base "$BASE_SHA" --head "$HEAD_SHA"
        ;;
    metrics)
        docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T php \
            python3 scripts/ci/ci-test-reports.py validate-junit
        bash scripts/make/make.sh phpmetrics | tee "$RUNNER_TEMP/phpmetrics-output.txt"
        ;;
    phploc)
        bash scripts/make/make.sh phploc | tee "$RUNNER_TEMP/phploc-output.txt"
        ;;
    *)
        echo "Unknown CI phase: $1" >&2
        exit 2
        ;;
esac
