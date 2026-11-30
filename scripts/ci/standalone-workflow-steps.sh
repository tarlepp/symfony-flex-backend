#!/usr/bin/env bash

#
# Run one standalone workflow or PHP bootstrap phase on the GitHub runner.
#
# Usage: bash scripts/ci/standalone-workflow-steps.sh PHASE
# Callers: standalone maintenance/security workflows and php-bootstrap.
# The readiness and Composer synchronization pipelines propagate both failures;
# overview phases append to GITHUB_STEP_SUMMARY using the shared renderer.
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
            'Updates are advisory; incomplete checks fail the workflow. See the step log for details.' \
            'Action and workflow tool update check' "$UPDATES" \
            'Update finding' "$UPDATE_RESULT" >> "$GITHUB_STEP_SUMMARY"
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
