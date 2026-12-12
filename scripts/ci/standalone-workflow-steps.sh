#!/usr/bin/env bash

#
# Run one standalone workflow or PHP bootstrap phase on the GitHub runner.
#
# Usage:
#   From the repository root on the GitHub runner after checkout:
#     bash scripts/ci/standalone-workflow-steps.sh PHASE
#
# Details:
#   Phases: php-minor-readiness, sync-composer, bootstrap-identity and
#   {action-updates,dependency-review,codeql,scorecard,vulnerability-scan}-overview.
#   The readiness and Composer pipelines propagate failures from either command.
#   Overview phases append to GITHUB_STEP_SUMMARY using the shared renderer;
#   bootstrap-identity appends the runner UID/GID to GITHUB_OUTPUT.
#
# Effects:
#   Readiness can prepare migration files and build a candidate image. Composer
#   synchronization updates manifests/locks through the existing CI PHP service.
#
# Callers:
#   GitHub Actions:
#     - `.github/actions/php-bootstrap/action.yml` reads the runner identity.
#     - `.github/workflows/docker-image-updates.yml` runs readiness and sync.
#     - `.github/workflows/action-updates.yml` renders its overview.
#     - `.github/workflows/dependency-review.yml` renders its overview.
#     - `.github/workflows/codeql.yml` renders its overview.
#     - `.github/workflows/scorecard.yml` renders its overview.
#     - `.github/workflows/vulnerability-scan.yml` renders its overview.
#

set -eo pipefail

case "${1:-}" in
    php-minor-readiness)
        GITHUB_STEP_SUMMARY="$RUNNER_TEMP/php-minor-readiness.md" \
            bash scripts/docker/docker-images.sh check-php-minor --prepare 2>&1 |
            tee "$RUNNER_TEMP/php-minor-readiness.log"
        ;;
    sync-composer)
        git show HEAD:Dockerfile |
            docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T \
                -e COMPOSER_HOME=/tmp/composer php bash scripts/sync-composer-php.sh
        ;;
    bootstrap-identity)
        echo "uid=$(id -u)" >> "$GITHUB_OUTPUT"
        echo "gid=$(id -g)" >> "$GITHUB_OUTPUT"
        ;;
    action-updates-overview)
        bash scripts/ci/ci-workflow-overview.sh \
            'Tool updates are advisory; Action updates require PR review. Incomplete checks fail the workflow.' \
            'Action and workflow tool update check' "$UPDATES" \
            'Update finding' "$UPDATE_RESULT" \
            'Action update PR' "${PR_OUTCOME:-unavailable}" >> "$GITHUB_STEP_SUMMARY"

        if [[ -n "${PR_URL:-}" ]]; then
            printf '\nReview the [Action update PR](%s), upstream compatibility and PR CI before merging.\n' \
                "$PR_URL" >> "$GITHUB_STEP_SUMMARY"
        fi
        ;;
    dependency-review-overview)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the dependency review step log for findings and failure details.' \
            'Dependency review' "$REVIEW" >> "$GITHUB_STEP_SUMMARY"
        ;;
    codeql-overview)
        bash scripts/ci/ci-workflow-overview.sh \
            'CodeQL analyzes GitHub Actions workflows, not PHP. See step logs and Code scanning for details.' \
            'CodeQL initialization' "$INITIALIZE" \
            'Workflow analysis and upload' "$ANALYZE" >> "$GITHUB_STEP_SUMMARY"
        ;;
    scorecard-overview)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the SARIF artifact, Code scanning and step logs for findings.' \
            'Scorecard analysis' "$ANALYSIS" \
            'SARIF artifact upload' "$ARTIFACT" \
            'Code scanning upload' "$UPLOAD" >> "$GITHUB_STEP_SUMMARY"
        ;;
    vulnerability-scan-overview)
        bash scripts/ci/ci-workflow-overview.sh \
            'The blocking scan checks fixable HIGH and CRITICAL OS and library vulnerabilities. Failure can indicate findings or an error; see scan logs. SARIF generation does not imply upload success or absence of findings.' \
            'Image build' "$BUILD" \
            'Trivy SARIF report' "$SARIF" \
            'Code scanning upload' "$UPLOAD" \
            'Blocking Trivy scan' "$SCAN" >> "$GITHUB_STEP_SUMMARY"
        ;;
    *)
        echo "Usage: $0 PHASE" >&2
        exit 2
        ;;
esac
