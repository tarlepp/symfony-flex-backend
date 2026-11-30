#!/usr/bin/env bash

#
# Render core CI job overviews with the shared summary renderer.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/ci-job-overview.sh PHASE
#
# Details:
#   PHASE is the core CI job ID. Workflow steps supply their outcome variables;
#   each phase delegates rendering and appends to GITHUB_STEP_SUMMARY.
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
    lint-configuration)
        bash scripts/ci/ci-workflow-overview.sh \
            'Checks are selected by changed paths; see step logs for details.' \
            'Bootstrap' "$BOOTSTRAP" 'Application information' "$INFO" \
            'Composer validation' "$COMPOSER" 'Runtime requirements' "$REQUIREMENTS" \
            'Symfony YAML' "$YAML" 'Development tooling checks' "$TOOLING" \
            'Pyright' "$PYRIGHT" \
            'Compose and Dev Container' "$COMPOSE" >> "$GITHUB_STEP_SUMMARY"
        ;;
    lint-documentation)
        bash scripts/ci/ci-workflow-overview.sh \
            'Markdown lint is selected by changed paths; see step logs for details.' \
            'Bootstrap' "$BOOTSTRAP" 'Markdown lint' "$MARKDOWN" \
            'Metadata and links' "$DOCUMENTATION" >> "$GITHUB_STEP_SUMMARY"
        ;;
    lint-workflows)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the validation step log for errors and supported checks.' \
            'Bootstrap' "$BOOTSTRAP" 'Workflow and action validation' "$VALIDATION" >> "$GITHUB_STEP_SUMMARY"
        ;;
    security-check)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the security check logs for advisories and failure details.' \
            'Bootstrap' "$BOOTSTRAP" 'Symfony security checker' "$SYMFONY_SECURITY" \
            'Installed dependency audit' "$DEPENDENCY_SECURITY" \
            'Application and tool lockfile audits' "$LOCKED_SECURITY" >> "$GITHUB_STEP_SUMMARY"
        ;;
    gitleaks)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the Gitleaks step log and annotations for findings.' \
            'Gitleaks scan' "$SCAN" >> "$GITHUB_STEP_SUMMARY"
        ;;
    docker-image-verify-pins)
        bash scripts/ci/ci-workflow-overview.sh \
            'See the verification log and annotations for image pin details.' \
            'Multi-platform pin verification' "$VERIFY" >> "$GITHUB_STEP_SUMMARY"
        ;;
    docker-image-check-updates)
        if [[ "$AUTHENTICATION_ELIGIBLE" == false && "$AUTHENTICATION" == skipped ]]; then
            AUTHENTICATION='skipped (expected)'
        fi

        bash scripts/ci/ci-workflow-overview.sh \
            'Version updates are advisory; see the update check log for candidates.' \
            'Docker Hub credential check' "$AUTHENTICATION" 'Bootstrap' "$BOOTSTRAP" \
            'Helper regression tests' "$TESTS" 'Image version check' "$UPDATES" >> "$GITHUB_STEP_SUMMARY"
        ;;
    statistics)
        bash scripts/ci/ci-workflow-overview.sh \
            'Informational only; failures do not block the merge gate. See step logs for diagnostics.' \
            'Bootstrap' "$BOOTSTRAP" 'Tool versions' "$VERSIONS" 'Project files' "$PROJECT" \
            'PR changes' "$PR_CHANGES" \
            'Dependency licenses' "$LICENSES" 'Docker builder platforms' "$PLATFORMS" >> "$GITHUB_STEP_SUMMARY"
        ;;
    lightweight-analyzers)
        bash scripts/ci/ci-workflow-overview.sh \
            'See step logs for findings; phploc.json is available as an artifact when uploaded.' \
            'Bootstrap' "$BOOTSTRAP" 'PHP CodeSniffer' "$PHPCS" 'ECS' "$ECS" \
            'PHPLint' "$PHPLINT" 'PHP Parallel Lint' "$PARALLEL_LINT" \
            'PHPLoc' "$PHPLOC" 'PHPLoc artifact' "$ARTIFACT" >> "$GITHUB_STEP_SUMMARY"
        ;;
    static-analyzers)
        if [[ "$ARTIFACT" == skipped && ( "$ANALYZER" == PHPStan || "$ANALYZER" == 'PHP Insights' ) ]]; then
            ARTIFACT='skipped (expected)'
        fi

        bash scripts/ci/ci-workflow-overview.sh \
            'See the analyzer log and annotations for findings; only Psalm uploads a JSON artifact.' \
            'Analyzer' "$ANALYZER" 'Bootstrap' "$BOOTSTRAP" \
            'Analysis' "$ANALYSIS" 'Psalm artifact' "$ARTIFACT" >> "$GITHUB_STEP_SUMMARY"
        ;;
    test)
        bash scripts/ci/ci-workflow-overview.sh \
            'Test totals and coverage appear separately when reports are available; see logs and artifacts for details.' \
            'Bootstrap' "$BOOTSTRAP" 'CI configuration' "$CONFIGURE" \
            'Dependency installation' "$INSTALL" 'PHPUnit' "$PHPUNIT" \
            'PhpMetrics report' "$METRICS" 'Report verification' "$VERIFY" \
            'Test and coverage summary' "$SUMMARY" 'Clover artifact' "$CLOVER" \
            'JUnit artifact' "$JUNIT" 'HTML coverage artifact' "$COVERAGE" \
            'PhpMetrics artifact' "$METRICS_ARTIFACT" >> "$GITHUB_STEP_SUMMARY"
        ;;
    report)
        if [[ "$COVERALLS_TOKEN" == 'not available' ]]; then
            [[ "$INSTALL" != skipped ]] || INSTALL='skipped (expected)'
            [[ "$COVERALLS" != skipped ]] || COVERALLS='skipped (expected)'
        fi

        if [[ "$SONAR_TOKEN_STATUS" == 'not available' ]]; then
            [[ "$PREPARE" != skipped ]] || PREPARE='skipped (expected)'
            [[ "$SONAR" != skipped ]] || SONAR='skipped (expected)'
        fi

        bash scripts/ci/ci-workflow-overview.sh \
            'Uploads require their respective tokens; see step logs for reporting details.' \
            'Reporting selection' "$REPORTING" 'Clover download' "$CLOVER" \
            'JUnit download' "$JUNIT" 'Bootstrap' "$BOOTSTRAP" \
            'Coveralls token' "$COVERALLS_TOKEN" 'Sonar token' "$SONAR_TOKEN_STATUS" \
            'Coveralls installation' "$INSTALL" 'Coveralls upload' "$COVERALLS" \
            'Sonar report preparation' "$PREPARE" 'SonarQube scan' "$SONAR" >> "$GITHUB_STEP_SUMMARY"
        ;;
    docker-build)
        bash scripts/ci/ci-workflow-overview.sh \
            'The image artifact is retained for one day for the Trivy scan; Docker Build supplies its own build details.' \
            'Buildx setup' "$BUILDX" 'Image build' "$BUILD" \
            'Image artifact upload' "$ARTIFACT" >> "$GITHUB_STEP_SUMMARY"
        ;;
    docker-scan)
        if [[ "$SARIF_ELIGIBILITY" == 'not eligible' ]]; then
            [[ "$SARIF" != skipped ]] || SARIF='skipped (expected)'
            [[ "$UPLOAD" != skipped ]] || UPLOAD='skipped (expected)'
        fi

        bash scripts/ci/ci-workflow-overview.sh \
            'The blocking scan checks fixable HIGH and CRITICAL OS and library vulnerabilities. Failure can indicate findings or an error; see scan logs. SARIF generation does not imply upload success or absence of findings.' \
            'Image artifact download' "$IMAGE" 'Blocking Trivy scan' "$SCAN" \
            'PR SARIF eligibility (same-repository PRs only)' "$SARIF_ELIGIBILITY" \
            'PR SARIF generation' "$SARIF" 'Code scanning upload' "$UPLOAD" >> "$GITHUB_STEP_SUMMARY"
        ;;
    *)
        echo "Unknown CI phase: $1" >&2
        exit 2
        ;;
esac
