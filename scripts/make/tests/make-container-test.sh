#!/usr/bin/env bash

#
# Test Make's local and CI command routing with a strict Docker mock.
#
# Usage:
#   From the repository root on the Docker host or in the PHP container:
#     make test-make-routing
#   Direct invocation from the repository root inside the container:
#     bash scripts/make/tests/make-container-test.sh
#
# Details:
#   Covers forwarding, forbidden commands, dry runs, environment-name isolation,
#   color propagation, and failure handling without contacting Docker.
#
# Callers:
#   Makefile:
#     - `test-make-routing` target.
#   Scripts:
#     - `scripts/tests/command-output-contract-test.sh` runs this fixture.
#

set -euo pipefail

cd "$(dirname "$0")/../../.."

# Isolate Docker calls so routing tests never contact the real daemon.
temporary=$(mktemp -d)
trap 'rm -rf "$temporary"' EXIT
export DOCKER_CALLS="$temporary/docker-calls"

cat > "$temporary/docker" <<'MOCK'
#!/usr/bin/env bash

{
    printf '%s\n' "$*"
    printf 'COLOR=%s NO_COLOR=%s PROGRESS=%s SHARED=%s\n' \
        "${COLOR:-}" "${NO_COLOR:-}" "${PROGRESS:-}" "${OUTPUT_PROGRESS_SHARED:-}"
    printf 'NATIVE_COLOR=%s\n' "${NATIVE_COLOR:-}"
} >> "$DOCKER_CALLS"

unexpected_call() {
    printf 'Unexpected Docker command: %s\n' "$original_command" >&2
    exit 64
}

original_command="$*"

case "$*" in
    info)
        exit 0
        ;;
    'version --format Docker client: {{.Client.Version}} / Engine: {{.Server.Version}}')
        exit "${DOCKER_EXIT_CODE:-0}"
        ;;
esac

[ "${1:-}" = compose ] || unexpected_call
shift

# Local and CI routing use these exact Compose prefixes.
if [ "${1:-}" = -f ]; then
    [ "$#" -ge 4 ] || unexpected_call
    [ "$1 $2 $3 $4" = '-f compose.yaml -f docker/ci-compose.yaml' ] || unexpected_call
    shift 4
fi

case "$*" in
    version)
        exit 0
        ;;
    'version --short'|'ps --services --status running')
        exit "${DOCKER_EXIT_CODE:-0}"
        ;;
    'ps --all --format {{.Service}}|{{.State}}|{{.Health}} php')
        printf 'php|running|\nnginx|running|\nmariadb|running|\n'
        exit 0
        ;;
    'exec php bash --rcfile /app/scripts/make/bashrc.sh -i')
        exit "${DOCKER_EXIT_CODE:-0}"
        ;;
esac

# Accept forwarding arguments, not arbitrary Compose execution or mutation.
[ "${1:-}" = exec ] && [ "${2:-}" = -T ] || unexpected_call
shift 2

while [ "${1:-}" = --env ]; do
    [ "$#" -ge 2 ] || unexpected_call
    [[ "$2" =~ ^[A-Z_][A-Z0-9_]*$ ]] || unexpected_call
    shift 2
done

[ "$#" -eq 4 ] || unexpected_call
[ "$1 $2 $3" = 'php bash scripts/make/make.sh' ] || unexpected_call
[[ "$4" =~ ^[a-z][a-z0-9-]*$ ]] || unexpected_call

exit "${DOCKER_EXIT_CODE:-0}"
MOCK
chmod +x "$temporary/docker"
export PATH="$temporary:$PATH"
unset PROGRESS OUTPUT_PROGRESS_SHARED GITHUB_WORKFLOW DATABASE_URL CI XDEBUG_MODE COVERALLS_REPO_TOKEN \
    COVERALLS_RUN_LOCALLY GITHUB_TOKEN GITHUB_ACTIONS GITHUB_RUN_ID GITHUB_RUN_NUMBER GITHUB_JOB \
    GITHUB_REF GITHUB_SHA GITHUB_HEAD_REF GITHUB_REPOSITORY GITHUB_EVENT_NAME GITHUB_BASE_REF \
    GITHUB_SERVER_URL GITHUB_OUTPUT DEPENDENCY_OPTIONS SHELLCHECK ACTION_FILE TOOL_PINS_FILE \
    COMPOSER_CACHE_DIR OLD_DOCKERFILE RECIPE OUTPUT_RUN_GROUPED OUTPUT_RUN_TARGET OUTPUT_RUN_TARGET_ACTIVE \
    BASE_SHA HEAD_SHA EVENT_NAME

host_make() {
    make --no-print-directory INSIDE_DOCKER_CONTAINER=0 INSIDE_CONTAINER_RUNTIME=0 "$@"
}

# Unknown calls fail even when ordinary forwarded commands are configured to pass.
for injected_status in 0 7; do
    for unexpected in \
        'unexpected version' \
        'compose down' \
        'compose exec -T php bash scripts/unexpected.sh check-skills' \
        'compose exec -T --env CI=true php bash scripts/make/make.sh check-skills'; do
        status=0
        # Split these fixed argument fixtures as a command line, without eval.
        read -r -a arguments <<< "$unexpected"

        DOCKER_EXIT_CODE="$injected_status" "$temporary/docker" "${arguments[@]}" \
            > "$temporary/unexpected-command" 2>&1 || status=$?

        [ "$status" -eq 64 ]
        grep -Fxq "Unexpected Docker command: $unexpected" "$temporary/unexpected-command"
    done
done

# Image pin updates are host-only, including in dry runs.
: > "$DOCKER_CALLS"
host_make -n docker-image-update-pins > "$temporary/image-update-command"

grep -Fq './scripts/docker/docker-images.sh update-pins' "$temporary/image-update-command"

if grep -q 'exec -T' "$DOCKER_CALLS"; then
    echo "Docker image updates must run on the host." >&2
    exit 1
fi

if make --no-print-directory INSIDE_DOCKER_CONTAINER=1 INSIDE_CONTAINER_RUNTIME=1 \
    docker-image-update-pins > "$temporary/image-update-container" 2>&1; then
    echo "Docker image updates must reject execution inside the container." >&2
    exit 1
fi

# Docker maintenance modes stay on the host and never prepare upgrade changes.
for target in docker-image-check-updates-advisory docker-check-php-minor ci-diagnostics lint-compose; do
    : > "$DOCKER_CALLS"
    host_make -n "$target" > "$temporary/docker-mode-command"

    grep -Eq 'scripts/(docker/docker-images|ci/ci-failure-diagnostics|ci/ci-validate-compose).sh' "$temporary/docker-mode-command"

    if grep -q 'exec -T\|--prepare' "$temporary/docker-mode-command" || [ -s "$DOCKER_CALLS" ]; then
        echo "Docker maintenance modes must remain host-only and must not prepare upgrades." >&2
        exit 1
    fi

    if make --no-print-directory INSIDE_DOCKER_CONTAINER=1 INSIDE_CONTAINER_RUNTIME=1 \
        "$target" > "$temporary/docker-mode-container" 2>&1; then
        echo "Docker maintenance modes must reject container execution." >&2
        exit 1
    fi

    grep -q 'Run this target on the Docker host' "$temporary/docker-mode-container"
    grep -Fq "(make $target)" "$temporary/docker-mode-container"
done

# Production inventories stay host-side even under CI and in dry runs.
for target in tool-versions-production tool-versions-stack-production; do
    : > "$DOCKER_CALLS"
    GITHUB_WORKFLOW=CI host_make -n "$target" > "$temporary/production-inventory-command"

    grep -Fq 'docker compose -f compose.yaml -f compose.prod.yaml' "$temporary/production-inventory-command"
    [ ! -s "$DOCKER_CALLS" ]

    if grep -q 'docker/ci-compose.yaml\|scripts/make/make.sh' "$temporary/production-inventory-command"; then
        echo "Production inventory must not use CI Compose or run Make inside production." >&2
        exit 1
    fi

    if make --no-print-directory INSIDE_DOCKER_CONTAINER=1 INSIDE_CONTAINER_RUNTIME=1 \
        "$target" > "$temporary/production-inventory-container" 2>&1; then
        echo "Production inventories must reject container execution." >&2
        exit 1
    fi

    grep -q 'Run this target on the Docker host' "$temporary/production-inventory-container"
done

# Pre-PR checks orchestrate host and container commands and reject container use.
: > "$DOCKER_CALLS"
if make --no-print-directory INSIDE_DOCKER_CONTAINER=1 INSIDE_CONTAINER_RUNTIME=1 \
    pre-pr-checks > "$temporary/pre-pr-checks-container" 2>&1; then
    echo "Pre-PR checks must reject execution inside the container." >&2
    exit 1
fi

if make --no-print-directory INSIDE_DOCKER_CONTAINER=1 INSIDE_CONTAINER_RUNTIME=1 \
    pre-pr-checks-all > "$temporary/pre-pr-checks-all-container" 2>&1; then
    echo "All pre-PR checks must reject execution inside the container." >&2
    exit 1
fi

grep -q 'Run this target on the Docker host' "$temporary/pre-pr-checks-container"
grep -q 'Run this target on the Docker host' "$temporary/pre-pr-checks-all-container"

if [ -s "$DOCKER_CALLS" ]; then
    echo "Pre-PR checks must not be forwarded into the container." >&2
    exit 1
fi

# Make dry runs must not invoke the selector or any nested checks.
: > "$DOCKER_CALLS"
host_make -n pre-pr-checks > "$temporary/pre-pr-checks-dry-run" 2>&1

grep -Fq 'Skipping pre-PR checks in Make dry-run mode.' "$temporary/pre-pr-checks-dry-run"

if [ -s "$DOCKER_CALLS" ]; then
    echo "Pre-PR check dry runs must not invoke Docker." >&2
    exit 1
fi

# Registered application targets forward to the PHP container.
for target in ci-detect-changes cache-clear cache-warmup clear clear-tools run-tests check-skills lint-workflows \
    lint-markdown lint-python typecheck-python composer-validate install application-info check-requirements \
    tool-versions report-coveralls generate-ssl-cert prepare-sonar-reports test-command-output \
    validate-junit-report verify-test-reports test-report-summary \
    test-workflow-tool-updates \
    test-command-output-core test-make-launcher test-make-check-output test-make-quality-output \
    test-make-lifecycle-output test-make-information-output test-pre-pr-checks \
    test-check-outcomes test-workflow-output test-composer-updates test-composite-action-shell \
    test-ci-gates test-analyzer-workflow test-composer-cache test-ci-workflow-steps \
    test-standalone-workflow-steps test-docker-image-workflow test-cve-remediation test-local-certificates \
    configuration generate-jwt-keys run-tests-php run-tests-phpdbg infection phpmetrics phpcs \
    ecs ecs-fix phpinsights phplint php-parallel-lint psalm psalm-shepherd psalm-github \
    phpstan phpstan-github lint-configuration lint-yaml check-dependencies-latest \
    check-dependencies-minor check-dependencies-patch check-licenses update update-tools recipe-update \
    install-tools local-configuration composer-normalize composer-require-checker composer-unused \
    phploc check-security check-action-updates show-action-pins show-workflow-tool-pins \
    lint-composite-action-shell check-workflow-tool-updates \
    check-action-updates-strict check-composer-cache project-stats configure-ci sync-composer-php; do
    : > "$DOCKER_CALLS"

    if [ "$target" = tool-versions ]; then
        if ! host_make "$target" > "$temporary/forwarded-versions" 2>&1; then
            cat "$temporary/forwarded-versions" >&2
            exit 1
        fi
    else
        host_make "$target"
    fi

    if [ "$target" = ci-detect-changes ]; then
        grep -Eq 'compose exec -T .*--env BASE_SHA --env HEAD_SHA --env EVENT_NAME .*php bash scripts/make/make.sh ci-detect-changes$' "$DOCKER_CALLS"
    else
        grep -Eq "compose exec -T --env COLOR --env NO_COLOR --env NATIVE_COLOR --env PROGRESS --env OUTPUT_PROGRESS_SHARED +php bash scripts/make/make.sh $target$" "$DOCKER_CALLS"
    fi
done

# Statistics revisions preserve argument boundaries in local and CI forwarding.
for context in local ci; do
    : > "$DOCKER_CALLS"
    if [ "$context" = ci ]; then
        GITHUB_WORKFLOW=local-ci host_make project-stats \
            BASE_SHA='base path; literal' HEAD_SHA='head path; literal'

        grep -Fq 'compose -f compose.yaml -f docker/ci-compose.yaml exec -T' "$DOCKER_CALLS"
    else
        host_make project-stats BASE_SHA='base path; literal' HEAD_SHA='head path; literal'
    fi

    grep -Eq 'exec -T .*--env BASE_SHA --env HEAD_SHA .*php bash scripts/make/make.sh project-stats$' "$DOCKER_CALLS"

    if grep -q 'base path; literal\|head path; literal' "$DOCKER_CALLS"; then
        echo "Statistics revisions must be forwarded by name, never interpolated." >&2
        exit 1
    fi
done

# Patch synchronization forwards the explicit source path without interpolation.
: > "$DOCKER_CALLS"
GITHUB_WORKFLOW=local-ci host_make sync-composer-php OLD_DOCKERFILE='/app/old Dockerfile; literal'

grep -Eq 'compose -f compose.yaml -f docker/ci-compose.yaml exec -T .*--env OLD_DOCKERFILE .*php bash scripts/make/make.sh sync-composer-php$' "$DOCKER_CALLS"

if grep -q 'old Dockerfile; literal' "$DOCKER_CALLS"; then
    echo "Old Dockerfile paths must be forwarded by name, never interpolated." >&2
    exit 1
fi

# Recipe names are forwarded by name, never interpolated into the host command.
: > "$DOCKER_CALLS"
host_make recipe-update RECIPE='vendor/package; literal'

grep -Eq 'compose exec -T .*--env RECIPE .*php bash scripts/make/make.sh recipe-update$' "$DOCKER_CALLS"

if grep -q 'vendor/package; literal' "$DOCKER_CALLS"; then
    echo "Recipe names must be forwarded by name, never interpolated." >&2
    exit 1
fi

# Idle progress must not overwrite interactive input.
: > "$DOCKER_CALLS"
PROGRESS=always host_make recipe-update

grep -q 'PROGRESS=never' "$DOCKER_CALLS"

# ShellCheck selection is forwarded by name, never embedded in shell source.
: > "$DOCKER_CALLS"
host_make test-composite-action-shell SHELLCHECK='/app/tools/shell check; literal'

grep -Eq 'compose exec -T .*--env SHELLCHECK .*php bash scripts/make/make.sh test-composite-action-shell$' "$DOCKER_CALLS"

if grep -q 'shell check; literal' "$DOCKER_CALLS"; then
    echo "ShellCheck paths must not be interpolated into Docker arguments." >&2
    exit 1
fi

# Diagnostic paths are forwarded by name without shell interpolation.
: > "$DOCKER_CALLS"
host_make lint-composite-action-shell ACTION_FILE='/app/action file; literal.yml' SHELLCHECK='/usr/bin/shellcheck'

grep -Eq 'compose exec -T .*--env SHELLCHECK --env ACTION_FILE .*php bash scripts/make/make.sh lint-composite-action-shell$' "$DOCKER_CALLS"

if grep -q 'action file; literal' "$DOCKER_CALLS"; then
    echo "Action paths must not be interpolated into Docker arguments." >&2
    exit 1
fi

: > "$DOCKER_CALLS"
host_make show-workflow-tool-pins TOOL_PINS_FILE='/app/pin file; literal.json'

grep -Eq 'compose exec -T .*--env TOOL_PINS_FILE .*php bash scripts/make/make.sh show-workflow-tool-pins$' "$DOCKER_CALLS"

if grep -q 'pin file; literal' "$DOCKER_CALLS"; then
    echo "Inventory paths must not be interpolated into Docker arguments." >&2
    exit 1
fi

# CI cache checks use the CI Compose override and forward paths by name.
: > "$DOCKER_CALLS"
GITHUB_WORKFLOW=local-ci host_make check-composer-cache COMPOSER_CACHE_DIR='/home/dev/cache path; literal'

grep -Eq 'compose -f compose.yaml -f docker/ci-compose.yaml exec -T .*--env COMPOSER_CACHE_DIR .*php bash scripts/make/make.sh check-composer-cache$' "$DOCKER_CALLS"

if grep -q 'cache path; literal' "$DOCKER_CALLS"; then
    echo "Composer cache paths must not be interpolated into Docker arguments." >&2
    exit 1
fi

# GitHub output paths are forwarded by name without exposing their values.
: > "$DOCKER_CALLS"
GITHUB_OUTPUT=example-output-path host_make check-skills

grep -Eq 'compose exec -T .*--env GITHUB_OUTPUT .*php bash scripts/make/make.sh check-skills$' "$DOCKER_CALLS"

if grep -q 'example-output-path' "$DOCKER_CALLS"; then
    echo "GitHub output paths must not be interpolated into Docker arguments." >&2
    exit 1
fi

# Pre-PR labels pass the Make target name through container forwarding.
: > "$DOCKER_CALLS"
OUTPUT_RUN_TARGET=php-parallel-lint host_make php-parallel-lint

grep -Eq 'compose exec -T .*--env OUTPUT_RUN_TARGET .*php bash scripts/make/make.sh php-parallel-lint$' "$DOCKER_CALLS"

# Dependency report options survive host forwarding as environment names only.
: > "$DOCKER_CALLS"
host_make check-dependencies-minor DEPENDENCY_OPTIONS='--format=json --locked'

grep -Eq 'compose exec -T .*--env DEPENDENCY_OPTIONS .*php bash scripts/make/make.sh check-dependencies-minor$' "$DOCKER_CALLS"

if grep -q -- '--format=json' "$DOCKER_CALLS"; then
    echo "Dependency options must be forwarded by name, not interpolated into Docker arguments." >&2
    exit 1
fi

# Host-side stack inventory honors color controls.
host_make tool-versions COLOR=always > "$temporary/stack-output" 2>&1

grep -Fq '[RUN]' "$temporary/stack-output"
grep -Fq $'\033[34mStack platform versions' "$temporary/stack-output"
grep -Fq '[OK]' "$temporary/stack-output"

host_make tool-versions COLOR=always NO_COLOR=1 > "$temporary/stack-plain" 2>&1

if grep -q $'\033' "$temporary/stack-plain"; then
    echo "NO_COLOR must disable host stack inventory colors." >&2
    exit 1
fi

# Interactive shells keep their host-side Compose invocation.
: > "$DOCKER_CALLS"
host_make bash > "$temporary/bash-output" 2>&1

grep -Fq 'Opening Bash in the PHP container' "$temporary/bash-output"
grep -Fq 'compose exec php bash --rcfile /app/scripts/make/bashrc.sh -i' "$DOCKER_CALLS"

# Forward native color choices, with NO_COLOR taking precedence.
: > "$DOCKER_CALLS"
host_make test-docker-images COLOR=always NO_COLOR=1

grep -q 'COLOR=always NO_COLOR=1' "$DOCKER_CALLS"
grep -q 'NATIVE_COLOR=never' "$DOCKER_CALLS"
grep -Eq 'php bash scripts/make/make.sh test-docker-images$' "$DOCKER_CALLS"

: > "$DOCKER_CALLS"
host_make test-docker-images COLOR=always NO_COLOR=

grep -q 'NATIVE_COLOR=always' "$DOCKER_CALLS"

# Dry runs show forwarded commands without executing them.
: > "$DOCKER_CALLS"
host_make -n cache-clear clear run-tests > "$temporary/dry-run-commands"

for target in cache-clear clear run-tests; do
    grep -Fq "php bash scripts/make/make.sh $target" "$temporary/dry-run-commands"
done

if grep -q 'exec -T' "$DOCKER_CALLS"; then
    echo "Dry-run unexpectedly executed a forwarded command." >&2
    exit 1
fi

# CI forwarding selects its Compose override and passes environment names only.
: > "$DOCKER_CALLS"
GITHUB_WORKFLOW=CI DATABASE_URL=example host_make run-tests-php

grep -Eq 'compose -f compose.yaml -f docker/ci-compose.yaml exec -T .*--env DATABASE_URL .*php bash scripts/make/make.sh run-tests-php$' "$DOCKER_CALLS"

if grep -q example "$DOCKER_CALLS"; then
    echo "Environment values must not be interpolated into Docker arguments." >&2
    exit 1
fi

# Report readers preserve CI forwarding, dry runs and container failures.
for target in validate-junit-report verify-test-reports test-report-summary; do
    : > "$DOCKER_CALLS"
    GITHUB_WORKFLOW=CI host_make "$target"

    grep -Eq "compose -f compose.yaml -f docker/ci-compose.yaml exec -T .*php bash scripts/make/make.sh $target$" "$DOCKER_CALLS"

    : > "$DOCKER_CALLS"
    host_make -n "$target" > "$temporary/report-dry-run"

    [ ! -s "$DOCKER_CALLS" ]
    grep -Fq "php bash scripts/make/make.sh $target" "$temporary/report-dry-run"

    if DOCKER_EXIT_CODE=7 host_make "$target" > "$temporary/report-failure" 2>&1; then
        echo "Report target container failures must propagate to Make." >&2
        exit 1
    fi

    grep -q 'Error 7' "$temporary/report-failure"
done

# A single container failure remains a Make failure.
if DOCKER_EXIT_CODE=7 host_make check-skills > "$temporary/failed-command" 2>&1; then
    echo "Container failures must propagate to Make." >&2
    exit 1
fi

grep -q 'Error 7' "$temporary/failed-command"

# Multiple forwarded goals retain color, progress, and ordering.
: > "$DOCKER_CALLS"
host_make check-skills lint-markdown COLOR=never

grep -Eq 'php bash scripts/make/make.sh check-skills$' "$DOCKER_CALLS"
grep -Eq 'php bash scripts/make/make.sh lint-markdown$' "$DOCKER_CALLS"
[ "$(grep -c 'compose exec -T' "$DOCKER_CALLS")" -eq 2 ]
grep -q 'COLOR=never NO_COLOR= PROGRESS=never SHARED=0' "$DOCKER_CALLS"

: > "$DOCKER_CALLS"
host_make check-skills PROGRESS=always

grep -q 'PROGRESS=always' "$DOCKER_CALLS"

# Mixed interactive and forwarded goals each use their own routing.
: > "$DOCKER_CALLS"
host_make bash check-skills COLOR=always > "$temporary/mixed-bash-output" 2>&1

grep -Fq 'Opening Bash in the PHP container' "$temporary/mixed-bash-output"
grep -Fq 'compose exec php bash --rcfile /app/scripts/make/bashrc.sh -i' "$DOCKER_CALLS"
grep -Eq 'php bash scripts/make/make.sh check-skills$' "$DOCKER_CALLS"

# Multiple CI goals preserve environment isolation and color policy.
: > "$DOCKER_CALLS"
GITHUB_WORKFLOW=CI CI=true XDEBUG_MODE=coverage host_make check-skills lint-markdown COLOR=always NO_COLOR=1

[ "$(grep -c 'compose -f compose.yaml -f docker/ci-compose.yaml exec -T' "$DOCKER_CALLS")" -eq 2 ]
grep -q -- '--env CI' "$DOCKER_CALLS"
grep -q -- '--env XDEBUG_MODE' "$DOCKER_CALLS"
grep -q 'COLOR=always NO_COLOR=1 PROGRESS=never' "$DOCKER_CALLS"

if grep -q -- '--env CI=true\|--env XDEBUG_MODE=coverage' "$DOCKER_CALLS"; then
    echo "CI environment values must not be interpolated into Docker arguments." >&2
    exit 1
fi

# A failing first goal stops later forwarded goals and suppresses success.
: > "$DOCKER_CALLS"
if DOCKER_EXIT_CODE=7 host_make check-skills lint-markdown > "$temporary/failed-multiple" 2>&1; then
    echo "Multiple goals must retain a blocking container failure." >&2
    exit 1
fi

grep -Eq 'php bash scripts/make/make.sh check-skills$' "$DOCKER_CALLS"

if grep -Eq 'php bash scripts/make/make.sh lint-markdown$' "$DOCKER_CALLS"; then
    echo "Make unexpectedly continued after a blocking forwarded failure." >&2
    exit 1
fi

if grep -q '\[OK\]' "$temporary/failed-multiple"; then
    echo "Failed forwarded targets must not report success." >&2
    exit 1
fi

echo "Make container routing tests passed."
