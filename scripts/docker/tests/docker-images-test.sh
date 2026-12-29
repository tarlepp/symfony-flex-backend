#!/bin/bash

#
# Exercise docker-images.sh with isolated Dockerfiles and command mocks.
#
# Usage:
#   From the repository root on the Docker host or in the PHP container:
#     make test-docker-images
#   Direct invocation from the repository root inside the container:
#     bash scripts/docker/tests/docker-images-test.sh
#
# Details:
#   Docker, curl, and sleep are mocked; no daemon or registry is contacted, and
#   repository pins are not checked. Use make docker-image-verify-pins to
#   inspect actual project pins.
#
# Callers:
#   Makefile:
#     - `test-docker-images` target.
#   GitHub Actions:
#     - `.github/workflows/main.yml` runs the target through Make.
#     - `.github/workflows/docker-image-updates.yml` runs the target through Make.
#

set -Eeuo pipefail

SCRIPT="$(cd "$(dirname "$0")/.." && pwd)/docker-images.sh"
# shellcheck source=scripts/output/command-output.sh
source "$(dirname "$SCRIPT")/../output/command-output.sh"

WORK="$(mktemp -d)"
passed=0
current_case='fixture setup'
case_active=false
group_active=false
current_group=''
failed_command=''
failed_line=''

status_at_indent() {
    local indent=$1
    shift

    OUTPUT_STATUS_INDENT="$indent" output_status "$@"
}

finish_case() {
    if [ "$case_active" = true ]; then
        status_at_indent '    ' OK "$current_case"
        passed=$((passed + 1))
        case_active=false
    fi
}

finish_group() {
    if [ "$group_active" = true ]; then
        status_at_indent '  ' OK "$current_group"
        group_active=false
    fi
}

start_case() {
    finish_case

    current_case=$1
    case_active=true
    failed_command=''
    failed_line=''
}

start_group() {
    finish_case
    finish_group

    current_group=$1
    group_active=true
    current_case="$1 setup"
    printf '\n' >&2
    status_at_indent '  ' RUN "$current_group"
}

cleanup() {
    rm -f "$WORK/bin/docker" "$WORK/manifest.json" "$WORK/output" "$WORK/digest-output" "$WORK/summary" \
        "$WORK/advisory-summary" \
        "$WORK/bin/curl" "$WORK/tags.json" "$WORK/requests" \
        "$WORK/bin/sleep" "$WORK/docker-attempts" "$WORK/retry-delays" \
        "$WORK/Dockerfile" "$WORK/docker/nginx/Dockerfile" "$WORK/docker/mariadb/Dockerfile" \
        "$WORK/Makefile" "$WORK/scripts/docker/docker-images.sh" "$WORK/scripts/output/command-output.sh" \
        "$WORK/scripts/output/native-output.py" "$WORK/scripts/output/command-progress.py" \
        "$WORK/stdout" "$WORK/stderr" \
        "$WORK/scripts/docker/docker-images-real.sh" "$WORK/scripts/make/pre-pr-checks.sh" \
        "$WORK/scripts/make/targets/checks.mk" \
        "$WORK/scripts/make/targets/quality.mk" \
        "$WORK/scripts/make/targets/information.mk" \
        "$WORK/scripts/make/targets/tests.mk" \
        "$WORK/scripts/make/targets/reports.mk" \
        "$WORK/scripts/make/targets/setup.mk" \
        "$WORK/scripts/make/targets/lifecycle.mk" \
        "$WORK/scripts/make/targets/docker.mk" \
        "$WORK/bin/make"
    rmdir "$WORK/scripts/docker" "$WORK/scripts/make/targets" "$WORK/scripts/make" \
        "$WORK/scripts/output" "$WORK/scripts" \
        "$WORK/docker/nginx" "$WORK/docker/mariadb" "$WORK/docker" "$WORK/bin" "$WORK"
}

finish() {
    local status=$?

    trap - EXIT

    if [ "$status" -eq 0 ]; then
        finish_case
        finish_group
        output_status OK "Docker image tests: $passed scenarios passed"
    elif [ "$status" -eq 130 ] || [ "$status" -eq 143 ]; then
        if [ "$case_active" = true ]; then
            status_at_indent '    ' WARN "$current_case (exit $status)"
            case_active=false
        fi
        if [ "$group_active" = true ]; then
            status_at_indent '  ' WARN "$current_group (incomplete)"
            group_active=false
        fi
        output_status WARN "Docker image tests: interrupted during $current_case (exit $status)"
    else
        if [ "$case_active" = true ]; then
            status_at_indent '    ' FAIL "$current_case (exit $status)"
            case_active=false
        fi
        if [ "$group_active" = true ]; then
            status_at_indent '  ' FAIL "$current_group (incomplete)"
            group_active=false
        fi
        if [ -n "$failed_command" ]; then
            printf 'Assertion at line %s failed: %s\n' "$failed_line" "$failed_command" >&2
            printf 'Expected the assertion to succeed; actual exit: %s\n' "$status" >&2
        fi

        if [ -f "$WORK/output" ]; then
            printf '%s\n' 'Captured helper output:' >&2
            cat "$WORK/output" >&2
        fi

        output_status FAIL "Docker image tests: $passed scenarios passed before failure"
    fi

    cleanup
    exit "$status"
}

trap 'failed_command=$BASH_COMMAND; failed_line=$LINENO' ERR
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

oci_multi_platform_manifest='{
    "mediaType": "application/vnd.oci.image.index.v1+json",
    "manifests": [
        {"platform": {"os": "linux", "architecture": "amd64"}},
        {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}}
    ]
}'
docker_multi_platform_manifest='{
    "mediaType": "application/vnd.docker.distribution.manifest.list.v2+json",
    "manifests": [
        {"platform": {"os": "linux", "architecture": "amd64"}},
        {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}}
    ]
}'
single_platform_manifest='{
    "mediaType": "application/vnd.oci.image.manifest.v1+json",
    "config": {},
    "layers": []
}'
empty_index_manifest='{
    "mediaType": "application/vnd.oci.image.index.v1+json",
    "manifests": []
}'

write_base_dockerfiles() {
    local pin=$1 file

    for file in Dockerfile docker/nginx/Dockerfile docker/mariadb/Dockerfile; do
        printf 'FROM %s AS base\nFROM base AS final\n' "$pin" > "$WORK/$file"
    done
}

write_scratch_auxiliary_dockerfiles() {
    local file

    for file in docker/nginx/Dockerfile docker/mariadb/Dockerfile; do
        printf 'FROM scratch\n' > "$WORK/$file"
    done
}

write_tags() {
    local tag separator=''

    # Fixture tags are literal version names, without JSON escape characters.
    {
        printf '{"next":null,"results":['

        for tag in "$@"; do
            printf '%s{"name":"%s"}' "$separator" "$tag"
            separator=','
        done

        printf ']}\n'
    } > "$TEST_TAGS"
}

output_status RUN 'Docker image tests'
unset OUTPUT_RUN_GROUPED OUTPUT_RUN_GROUPED_SEPARATOR OUTPUT_RUN_GROUPED_STARTED \
    OUTPUT_RUN_TARGET OUTPUT_RUN_TARGET_ACTIVE
# Keep fixture output deterministic; progress-enabled behavior is tested explicitly.
export PROGRESS=never
printf '%s\n' \
    '  Offline regression tests using temporary Dockerfiles and mocked Docker/registry responses.' \
    '  Actual repository Dockerfile pins are NOT checked. To validate them, run: make docker-image-verify-pins' >&2

mkdir -p "$WORK/bin" "$WORK/docker/nginx" "$WORK/docker/mariadb" \
    "$WORK/scripts/docker" "$WORK/scripts/make/targets" "$WORK/scripts/output"
cp "$SCRIPT" "$WORK/scripts/docker/docker-images.sh"
cp "$(dirname "$SCRIPT")/../output/command-output.sh" \
    "$(dirname "$SCRIPT")/../output/command-progress.py" \
    "$(dirname "$SCRIPT")/../output/native-output.py" "$WORK/scripts/output/"
cp "$(dirname "$SCRIPT")/../../Makefile" "$WORK/Makefile"
cp "$(dirname "$SCRIPT")/../make/targets/checks.mk" "$WORK/scripts/make/targets/checks.mk"
cp "$(dirname "$SCRIPT")/../make/targets/quality.mk" "$WORK/scripts/make/targets/quality.mk"
cp "$(dirname "$SCRIPT")/../make/targets/information.mk" "$WORK/scripts/make/targets/information.mk"
cp "$(dirname "$SCRIPT")/../make/targets/tests.mk" "$WORK/scripts/make/targets/tests.mk"
cp "$(dirname "$SCRIPT")/../make/targets/reports.mk" "$WORK/scripts/make/targets/reports.mk"
cp "$(dirname "$SCRIPT")/../make/targets/setup.mk" "$WORK/scripts/make/targets/setup.mk"
cp "$(dirname "$SCRIPT")/../make/targets/lifecycle.mk" "$WORK/scripts/make/targets/lifecycle.mk"
cp "$(dirname "$SCRIPT")/../make/targets/docker.mk" "$WORK/scripts/make/targets/docker.mk"
cat > "$WORK/bin/docker" << 'EOF'
#!/bin/bash
set -euo pipefail

if [[ "$*" == "buildx imagetools inspect "* ]] && [ -n "${TEST_RETRY_TARGET:-}" ]; then
    target=digest
    [[ "$*" == *"inspect --raw "* ]] && target=manifest

    if [ "$target" = "$TEST_RETRY_TARGET" ]; then
        attempt=0
        [ ! -f "$TEST_ATTEMPTS" ] || read -r attempt < "$TEST_ATTEMPTS"
        attempt=$((attempt + 1))
        printf '%s\n' "$attempt" > "$TEST_ATTEMPTS"

        if [ "$attempt" -le "${TEST_RETRY_FAILURES:-1}" ]; then
            printf '%s\n' "${TEST_RETRY_MESSAGE:-unexpected status from HEAD request: 429 Too Many Requests}" >&2
            exit 1
        fi
    fi
fi

case "$*" in
    "buildx version") printf 'test buildx\n' ;;
    "buildx imagetools inspect --raw "*)
        if [ "${TEST_REQUIRE_PIN:-}" = 1 ] && ! [[ "${!#}" =~ @sha256:[a-f0-9]{64}$ ]]; then
            printf 'Update manifest must be inspected by digest\n' >&2
            exit 1
        fi

        if [ "${TEST_DOCKER_FAILURE:-}" = manifest ]; then
            printf 'Manifest unavailable\n' >&2
            exit 1
        fi

        if [ -n "${TEST_CURRENT_MANIFEST:-}" ] && [[ "${!#}" == *@sha256:bbbb* ]]; then
            printf '%s\n' "$TEST_CURRENT_MANIFEST"
        else
            cat "$TEST_MANIFEST"
        fi
        ;;
    "buildx imagetools inspect "*" --format {{.Manifest.Digest}}")
        if [ "${TEST_DOCKER_FAILURE:-}" = digest ]; then
            printf 'Digest lookup failed\n' >&2
            exit 1
        fi

        ref="${@: -3:1}"

        if [ -n "${TEST_EMPTY_IMAGE:-}" ] && [ "$ref" = "$TEST_EMPTY_IMAGE" ]; then
            printf 'sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n'
        elif [[ -n "${TEST_VERIFY_TAG_DIGEST+x}" ]] && [[ "$ref" != *@* ]]; then
            if [ "${TEST_VERIFY_TAG_FAILURE:-}" = 1 ]; then
                printf 'Tag digest lookup failed\n' >&2
                exit 1
            fi
            printf '%s\n' "$TEST_VERIFY_TAG_DIGEST"
        else
            printf '%s\n' "${TEST_DIGEST:-sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa}"
        fi
        ;;
    *)
        printf 'Unexpected Docker command: %s\n' "$*" >&2
        exit 1
        ;;
esac
EOF
chmod +x "$WORK/bin/docker"

cat > "$WORK/bin/sleep" << 'EOF'
#!/bin/bash
set -euo pipefail

if [ -n "${TEST_RETRY_TARGET:-}" ]; then
    if ! grep -Fq "Press Ctrl+C to stop, then run 'docker login docker.io'." "$TEST_OUTPUT"; then
        printf 'FAIL: login and cancellation guidance was not visible before waiting\n' >&2
        exit 1
    fi

    attempt="$(cat "$TEST_ATTEMPTS")"
    remaining=$((attempt * 10 - $(wc -l < "$TEST_RETRY_DELAYS") * 5))

    if [ "$attempt" -eq 2 ]; then
        remaining=$((remaining + 10))
    fi

    grep -Fq "attempt $((attempt + 1))/3 in ${remaining}s." "$TEST_OUTPUT"
fi

printf '%s\n' "$*" >> "$TEST_RETRY_DELAYS"
EOF
chmod +x "$WORK/bin/sleep"

export PATH="$WORK/bin:$PATH"
export TEST_MANIFEST="$WORK/manifest.json"
export TEST_ATTEMPTS="$WORK/docker-attempts"
export TEST_RETRY_DELAYS="$WORK/retry-delays"
export TEST_OUTPUT="$WORK/output"
export NO_COLOR=1
export IMAGE=test:fixture
export GITHUB_ACTIONS=true
export GITHUB_STEP_SUMMARY="$WORK/summary"

write_base_dockerfiles 'test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

cd "$WORK"

check() {
    local name="$1" expected="$2" manifest="$3" message="$4"
    local command status

    start_case "$name (digest and verify)"

    printf '%s\n' "$manifest" > "$TEST_MANIFEST"

    for command in digest verify; do
        : > "$GITHUB_STEP_SUMMARY"
        status=0

        bash "$SCRIPT" "$command" > "$WORK/output" 2>&1 || status=$?

        if [ "$status" -ne "$expected" ]; then
            printf 'FAIL: %s (%s): expected exit %s, got %s\n' "$name" "$command" "$expected" "$status"
            cat "$WORK/output"
            exit 1
        fi

        if [ "$expected" -eq 0 ]; then
            grep -q 'linux/amd64 linux/arm64/v8' "$WORK/output"
        else
            grep -q "$message" "$WORK/output"
        fi

        if [ "$command" = digest ]; then
            if [ "$expected" -eq 0 ]; then
                grep -q 'Pin reference:' "$WORK/output"
            elif grep -q 'Pin reference:' "$WORK/output"; then
                printf 'FAIL: %s: rejected image printed a pin reference\n' "$name"
                exit 1
            fi
        elif [ "$expected" -ne 0 ]; then
            grep -q '::error file=Dockerfile,line=1' "$WORK/output"
            grep -q ':x:' "$GITHUB_STEP_SUMMARY"
        fi
    done
}

start_group 'Manifest validation'
check 'OCI multi-platform index' 0 \
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}},
            {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
            {"platform": {"os": "unknown", "architecture": "unknown"}}
        ]
    }' ''

check 'Docker multi-platform list' 0 \
    '{
        "mediaType": "application/vnd.docker.distribution.manifest.list.v2+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
            {"platform": {"os": "linux", "architecture": "amd64"}}
        ]
    }' ''

check 'empty index' 1 "$empty_index_manifest" \
    'fewer than two distinct runnable platforms (none)'

check 'one platform plus attestation' 1 \
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}},
            {
                "platform": {"os": "unknown", "architecture": "unknown"},
                "annotations": {"vnd.docker.reference.type": "attestation-manifest"}
            }
        ]
    }' \
    'fewer than two distinct runnable platforms (linux/amd64)'

check 'duplicate platforms' 1 \
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}},
            {"platform": {"os": "linux", "architecture": "amd64"}}
        ]
    }' \
    'fewer than two distinct runnable platforms (linux/amd64)'

check 'missing and unknown platform fields' 1 \
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {},
            {"platform": {}},
            {"platform": {"os": "linux"}},
            {"platform": {"architecture": "amd64"}},
            {"platform": {"os": "linux", "architecture": "unknown"}},
            {"platform": {"os": "", "architecture": "amd64"}}
        ]
    }' \
    'fewer than two distinct runnable platforms (none)'

check 'attestation with platform metadata' 1 \
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}},
            {
                "platform": {"os": "linux", "architecture": "arm64"},
                "annotations": {"vnd.docker.reference.type": "attestation-manifest"}
            }
        ]
    }' \
    'fewer than two distinct runnable platforms (linux/amd64)'

check 'single-platform manifest' 1 "$single_platform_manifest" \
    '[Ss]ingle platform'

verify_pin_parity() {
    local name="$1" tag_digest="$2" expected="$3" message="$4" failure="${5:-}" status=0

    start_case "$name"

    : > "$GITHUB_STEP_SUMMARY"

    TEST_VERIFY_TAG_DIGEST="$tag_digest" TEST_VERIFY_TAG_FAILURE="$failure" \
        bash "$SCRIPT" verify > "$WORK/output" 2>&1 || status=$?

    if [ "$status" -ne "$expected" ] || ! grep -Fq -- "$message" "$WORK/output"; then
        printf 'FAIL: %s: expected exit %s and message "%s", got exit %s\n' \
            "$name" "$expected" "$message" "$status"
        cat "$WORK/output"
        exit 1
    fi
}

start_group 'Pinned tag/digest parity'
printf '%s\n' "$oci_multi_platform_manifest" > "$TEST_MANIFEST"

verify_pin_parity 'matching tag digest' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 0 \
    'Tag digest matches'

grep -Fxq '[OK] All Dockerfiles use valid multi-platform image pins' "$WORK/output"
PROGRESS=always IMAGE=unmatched:fixture make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 \
    docker-image-digest > "$WORK/output" 2>&1

# Remove text erased by the progress relay before checking rendered spacing.
awk '{ sub(/^.*\r\033\[K/, ""); print }' "$WORK/output" > "$WORK/digest-output"
grep -q -B 1 '^\[OK\] Inspected unmatched:fixture' "$WORK/digest-output"

if grep -B 1 '^\[OK\] Inspected unmatched:fixture' "$WORK/digest-output" | grep -q '^$'; then
    printf 'FAIL: image digest has blank padding before its main outcome\n'
    exit 1
fi

OUTPUT_RUN_GROUPED=1 verify_pin_parity 'grouped pin verification status' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 0 \
    'Tag digest matches'

if [ "$(head -n 1 "$WORK/output")" != '  Verifying external image pins in 3 Dockerfiles:' ]; then
    printf 'FAIL: grouped pin verification introduction was not indented\n'
    cat "$WORK/output"
    exit 1
fi

# Exercise the real Make recipe and helper together, including combined streams.
cat > "$WORK/Dockerfile" << 'EOF'
FROM test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AS base
COPY --from=other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa /tool /tool
FROM base AS final
EOF
TEST_VERIFY_TAG_DIGEST='sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' \
    make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 docker-image-verify-pins > "$WORK/output" 2>&1

grep -Fxq '[RUN] Repository Dockerfile pins (live registry verification)' "$WORK/output"
grep -Fxq '  Verifying external image pins in 3 Dockerfiles:' "$WORK/output"
grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '    line 1: test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"
grep -Fxq '    line 2: other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"
grep -Fxq '      [OK] Tag digest matches' "$WORK/output"
grep -Fxq '      [OK] Multi-platform: linux/amd64 linux/arm64/v8' "$WORK/output"
grep -Fxq '  Summary' "$WORK/output"
grep -Fxq '    Multi-platform base images:' "$WORK/output"
grep -Fxq '[OK] Repository Dockerfile pins (live registry verification)' "$WORK/output"

if grep -Fq '[OK] All Dockerfiles use valid multi-platform image pins' "$WORK/output"; then
    printf 'FAIL: Make output contains a duplicate success outcome\n'
    exit 1
fi

if grep -Fq '[RUN] Verifying' "$WORK/output"; then
    printf 'FAIL: unexpected nested verification run status\n'
    exit 1
fi

[[ $(< "$WORK/output") == *$'      [OK] Multi-platform: linux/amd64 linux/arm64/v8\n\n    line 2:'* ]]

OUTPUT_RUN_GROUPED=1 OUTPUT_RUN_TARGET=docker-image-verify-pins \
    make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 docker-image-verify-pins > "$WORK/output" 2>&1

grep -Fxq '  Verifying external image pins in 3 Dockerfiles:' "$WORK/output"
grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '    line 2: other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"
grep -Fxq '      [OK] Tag digest matches' "$WORK/output"
grep -Fxq '      ./docker/nginx/Dockerfile    OK' "$WORK/output"
grep -Fxq '      ./docker/mariadb/Dockerfile  OK' "$WORK/output"

OUTPUT_RUN_GROUPED=1 OUTPUT_RUN_TARGET=docker-image-verify-pins OUTPUT_RUN_TARGET_ACTIVE=1 \
    make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 docker-image-verify-pins > "$WORK/output" 2>&1

grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '    line 2: other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"

# Run the real pre-PR caller while selecting only image checks and mocking other commands.
cp "$(dirname "$SCRIPT")/../make/pre-pr-checks.sh" "$WORK/scripts/make/pre-pr-checks.sh"
mv "$WORK/scripts/docker/docker-images.sh" "$WORK/scripts/docker/docker-images-real.sh"
cat > "$WORK/scripts/docker/docker-images.sh" << 'EOF'
#!/bin/bash
if [ "$1" = check-updates ]; then exit 0; fi
exec "$(dirname "$0")/docker-images-real.sh" "$@"
EOF
chmod +x "$WORK/scripts/docker/docker-images.sh"
REAL_MAKE=$(command -v make)
export REAL_MAKE
cat > "$WORK/bin/make" << 'EOF'
#!/bin/bash
set -euo pipefail
case "$1" in
    ci-detect-changes)
        output="${GITHUB_OUTPUT#/app/}"
        for category in markdown documentation runtime composer yaml compose tooling workflows security images php tests docker; do
            if [ "$category" = images ]; then value=true; else value=false; fi
            printf '%s=%s\n' "$category" "$value" >> "$output"
        done
        ;;
    docker-image-verify-pins)
        exec "$REAL_MAKE" --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 "$1"
        ;;
    test-docker-images) ;;
    *) printf 'Unexpected Make target: %s\n' "$1" >&2; exit 64 ;;
esac
EOF
chmod +x "$WORK/bin/make"
bash "$WORK/scripts/make/pre-pr-checks.sh" > "$WORK/output" 2>&1

grep -Fxq '[RUN] Repository Dockerfile pins (live registry verification) (make docker-image-verify-pins)' "$WORK/output"
grep -Fxq '  Verifying external image pins in 3 Dockerfiles:' "$WORK/output"
grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '  ./docker/nginx/Dockerfile' "$WORK/output"
grep -Fxq '  ./docker/mariadb/Dockerfile' "$WORK/output"
grep -Fxq '    line 2: other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"
grep -Fxq '      [OK] Tag digest matches' "$WORK/output"
grep -Fxq '  Summary' "$WORK/output"
grep -Fxq '      ./docker/nginx/Dockerfile    OK' "$WORK/output"
grep -Fxq '[OK] Repository Dockerfile pins (live registry verification) (make docker-image-verify-pins)' "$WORK/output"

if grep -Fq '[OK] All Dockerfiles use valid multi-platform image pins' "$WORK/output"; then
    printf 'FAIL: pre-PR verification contains a duplicate success outcome\n'
    exit 1
fi

status=0
TEST_VERIFY_TAG_DIGEST='sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' \
    bash "$WORK/scripts/make/pre-pr-checks.sh" > "$WORK/output" 2>&1 || status=$?

[ "$status" -ne 0 ]
grep -Fq '      [FAIL] Tag digest mismatch:' "$WORK/output"
grep -q '^::error file=Dockerfile,line=2,title=Tag and digest do not match::' "$WORK/output"
grep -Fq '[FAIL] Repository Dockerfile pins (live registry verification)' "$WORK/output"

if grep -Eq '^\[FAIL\] [0-9]+ check\(s\) failed, see doc/DOCKER_MULTI_PLATFORM\.md$' "$WORK/output"; then
    printf 'FAIL: pre-PR verification contains a duplicate failure outcome\n'
    exit 1
fi

printf 'FROM test:fixture\n' > "$WORK/Dockerfile"
bash "$WORK/scripts/make/pre-pr-checks.sh" > "$WORK/output" 2>&1

grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fq '      [WARN] Not pinned with digest' "$WORK/output"
grep -q '^::warning file=Dockerfile,line=1,title=Base image not pinned::' "$WORK/output"
grep -Fq '[WARN] Base image checks completed with 1 warning(s)' "$WORK/output"
cat > "$WORK/Dockerfile" << 'EOF'
FROM test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AS base
COPY --from=other:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa /tool /tool
FROM base AS final
EOF
rm "$WORK/bin/make" "$WORK/scripts/docker/docker-images.sh"
mv "$WORK/scripts/docker/docker-images-real.sh" "$WORK/scripts/docker/docker-images.sh"
unset REAL_MAKE

COLOR=always NO_COLOR='' make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 \
    docker-image-verify-pins > "$WORK/stdout" 2> "$WORK/stderr"

grep -Fq $'      \033[32m[OK]\033[0m Tag digest matches' "$WORK/stdout"
grep -Fq $'\033[34m[RUN]\033[0m Repository Dockerfile pins' "$WORK/stderr"

COLOR=always NO_COLOR=1 make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 \
    docker-image-verify-pins > "$WORK/stdout" 2> "$WORK/stderr"

if grep -q $'\033' "$WORK/stdout" "$WORK/stderr"; then
    printf 'FAIL: NO_COLOR did not suppress verification colors\n'
    exit 1
fi

status=0
TEST_VERIFY_TAG_DIGEST='sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' \
    make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 \
    docker-image-verify-pins > "$WORK/output" 2>&1 || status=$?

[ "$status" -ne 0 ]
grep -Fq '      [FAIL] Tag digest mismatch:' "$WORK/output"
grep -Fq '::error file=Dockerfile,line=2,title=Tag and digest do not match::' "$WORK/output"
grep -Fq '[FAIL] Repository Dockerfile pins (live registry verification)' "$WORK/output"

if grep -Eq '^\[FAIL\] [0-9]+ check\(s\) failed, see doc/DOCKER_MULTI_PLATFORM\.md$' "$WORK/output"; then
    printf 'FAIL: Make output contains a duplicate failure outcome\n'
    exit 1
fi

if [ "$(grep -c '^\[FAIL\] ' "$WORK/output")" -ne 1 ]; then
    printf 'FAIL: Make output must contain one top-level failure outcome\n'
    cat "$WORK/output"
    exit 1
fi

printf 'FROM test:fixture\n' > "$WORK/Dockerfile"
make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 \
    docker-image-verify-pins > "$WORK/output" 2>&1

grep -Fq '      [WARN] Not pinned with digest' "$WORK/output"
grep -Fq '[WARN] Base image checks completed with 1 warning(s)' "$WORK/output"
grep -Fq '::warning file=Dockerfile,line=1,title=Base image not pinned::' "$WORK/output"

write_base_dockerfiles 'test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

verify_pin_parity 'mismatched tag digest fails verification' \
    'sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' 1 \
    'Tag digest mismatch: tag resolves to sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'

grep -Eq '^\[FAIL\] [0-9]+ check\(s\) failed, see doc/DOCKER_MULTI_PLATFORM\.md$' "$WORK/output"
grep -Fq '::error file=Dockerfile,line=1,title=Tag and digest do not match::' "$WORK/output"

verify_pin_parity 'tag digest lookup failure fails verification' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 1 \
    'Could not resolve current tag digest' 1

verify_pin_parity 'invalid tag digest fails verification' 'invalid-digest' 1 \
    'Invalid digest for current tag: invalid-digest'

printf 'FROM test@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AS base\nFROM base AS final\n' \
    > "$WORK/Dockerfile"

verify_pin_parity 'digest-only reference warns that parity cannot be checked' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 0 \
    'Cannot verify tag/digest parity: reference has no explicit tag'

grep -Fq '::warning file=Dockerfile,line=1' "$WORK/output"
grep -Fq 'OK (with warnings)' "$WORK/output"

printf 'FROM test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AS base\nFROM base AS final\n' \
    > "$WORK/Dockerfile"

start_group 'External COPY pin verification'
write_scratch_auxiliary_dockerfiles

cat > "$WORK/Dockerfile" << 'EOF'
FROM \
    --platform=linux/amd64 scratch AS base
FROM BASE AS final
COPY --from=BASE /bin/tool /bin/tool
COPY --from=0 /bin/tool /bin/tool
# External tool image follows.
COPY \
    # Keep the instruction start line in diagnostics.

    --from=test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
    /bin/tool /bin/tool
RUN printf "not an instruction" \
    COPY --from=ignored/tool:fixture /bin/tool /bin/tool
EOF

verify_pin_parity 'multiline external COPY pin and local stage exclusions' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 0 \
    'Tag digest matches'

grep -Fq 'line 7: test:fixture@sha256:' "$WORK/output"
# shellcheck disable=SC2016 # Literal backticks delimit Markdown code.
grep -Fq '| `Dockerfile` | 7 | `test:fixture@sha256:' "$GITHUB_STEP_SUMMARY"
[ "$(grep -c 'Tag digest matches' "$WORK/output")" -eq 1 ]

if grep -q '\[WARN\]\|ignored/tool\|line [2345]:' "$WORK/output"; then
    printf 'FAIL: verification included a local stage, scratch or a continued RUN\n'
    exit 1
fi

verify_pin_parity 'external COPY tag mismatch fails with instruction location' \
    'sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' 1 \
    'Tag digest mismatch'

grep -Fq '::error file=Dockerfile,line=7,title=Tag and digest do not match::' "$WORK/output"
grep -Fq ':x: Multi-platform:' "$GITHUB_STEP_SUMMARY"

verify_pin_parity 'external COPY tag lookup failure fails verification' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 1 \
    'Could not resolve current tag digest' 1

verify_pin_parity 'external COPY invalid tag digest fails verification' \
    'invalid-digest' 1 'Invalid digest for current tag'

TEST_DOCKER_FAILURE=manifest verify_pin_parity \
    'external COPY manifest lookup failure fails verification' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 1 \
    'Could not inspect image'

printf '%s\n' "$single_platform_manifest" > "$TEST_MANIFEST"

verify_pin_parity 'external COPY single-platform digest fails verification' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 1 \
    'Single platform digest'

cat > "$TEST_MANIFEST" << 'EOF'
{
    "mediaType": "application/vnd.oci.image.index.v1+json",
    "manifests": [
        {"platform": {"os": "linux", "architecture": "amd64"}}
    ]
}
EOF

verify_pin_parity 'external COPY single-platform index fails verification' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 1 \
    'fewer than two distinct runnable platforms'

printf 'FROM scratch\nCOPY --from=test:fixture /bin/tool /bin/tool\n' > "$WORK/Dockerfile"

verify_pin_parity 'unpinned external COPY warns without failing' \
    'sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' 0 \
    'Not pinned with digest'

grep -Fq '::warning file=Dockerfile,line=2' "$WORK/output"
grep -Fq 'OK (with warnings)' "$WORK/output"

write_base_dockerfiles 'test:fixture@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

start_group 'Version discovery and output formatting'
printf '%s\n' "$oci_multi_platform_manifest" > "$TEST_MANIFEST"
export TEST_REQUIRE_PIN=1

cat > "$WORK/bin/curl" << 'EOF'
#!/bin/bash
set -euo pipefail

printf '%s\n' "${!#}" >> "$TEST_REQUESTS"

if [[ "${!#}" == https://ghcr.io/token?* ]]; then
    if [ "${TEST_GHCR_MODE:-}" = token-failure ]; then
        exit 22
    fi

    printf '{"token":"fixture-token"}\n'
    exit 0
fi

if [[ "${!#}" == https://ghcr.io/v2/* ]]; then
    headers=''
    while [ "$#" -gt 0 ]; do
        if [ "$1" = --dump-header ]; then
            headers=$2
            break
        fi
        shift
    done
    [ -n "$headers" ]
    : > "$headers"

    case "${TEST_GHCR_MODE:-}" in
        failure) exit 22 ;;
        invalid) printf '{"name":"mlocati/install-php-extensions","tags":"invalid"}\n' ;;
        pagination|cycle)
            if [[ "${!#}" == *'last=1.0.0'* ]] && [ "${TEST_GHCR_MODE:-}" = pagination ]; then
                printf '{"name":"mlocati/install-php-extensions","tags":["2.0.0"]}\n'
            else
                printf 'Link: </v2/mlocati/install-php-extensions/tags/list?last=1.0.0&n=100>; rel="next"\r\n' > "$headers"
                printf '{"name":"mlocati/install-php-extensions","tags":["1.0.0"]}\n'
            fi
            ;;
        bad-link)
            printf 'Link: <https://example.com/tags?last=1.0.0&n=100>; rel="next"\r\n' > "$headers"
            printf '{"name":"mlocati/install-php-extensions","tags":["1.0.0"]}\n'
            ;;
        *)
            jq -c '{name:"mlocati/install-php-extensions", tags:[.results[].name]}' "$TEST_TAGS"
            ;;
    esac
    exit 0
fi

case "${TEST_TAG_MODE:-}" in
    failure)
        printf 'Registry unavailable\n' >&2
        exit 22
        ;;
    invalid)
        printf '{"message":"not a tags response"}\n'
        ;;
    cycle)
        if [ "$(wc -l < "$TEST_REQUESTS")" -gt 3 ]; then
            printf 'Pagination cycle was not detected\n' >&2
            exit 1
        fi

        if [[ "${!#}" == *'page=2'* ]]; then
            printf '{"results":[],"next":"https://hub.docker.com/v2/repositories/library/test/tags/?page=3"}\n'
        else
            printf '{"results":[],"next":"https://hub.docker.com/v2/repositories/library/test/tags/?page=2"}\n'
        fi
        ;;
    pagination)
        if [[ "${!#}" == *'page=2'* ]]; then
            cat << 'JSON'
{
    "next": null,
    "results": [
        {"name": "10.0.0-fpm-bookworm"},
        {"name": "99.0.0-fpm-alpine"},
        {"name": "11.0.0RC1-fpm-bookworm"},
        {"name": "12.0.0-rc-fpm-bookworm"}
    ]
}
JSON
        else
            cat << 'JSON'
{
    "next": "https://hub.docker.com/v2/repositories/library/test/tags/?page=2",
    "results": [
        {"name": "1.10.0-fpm-bookworm"},
        {"name": "1.9.9-fpm-bookworm"},
        {"name": "9.0.0-fpm-bookworm"}
    ]
}
JSON
        fi
        ;;
    *) cat "$TEST_TAGS" ;;
esac
EOF
chmod +x "$WORK/bin/curl"
export TEST_TAGS="$WORK/tags.json"
export TEST_REQUESTS="$WORK/requests"
export TEST_TAG_MODE=''

write_tags 1.9.9 1.10.0 2.0.0 2.0 latest 3.0.0-rc1 4.0.0-alpine v5.0.0

check_updates() {
    local name="$1" image="$2" expected="$3" message="$4" status=0

    start_case "$name"

    : > "$TEST_REQUESTS"

    IMAGE="$image" bash "$SCRIPT" check-updates "${@:5}" > "$WORK/output" 2>&1 || status=$?

    if [ "$status" -ne "$expected" ] || ! grep -Fq -- "$message" "$WORK/output"; then
        printf 'FAIL: %s: expected exit %s and message "%s", got exit %s\n' \
            "$name" "$expected" "$message" "$status"
        cat "$WORK/output"
        exit 1
    fi
}

check_updates 'stable major upgrade, excluding variants and prereleases' 'test:1.9.9@sha256:aaaa' 1 \
    '[WARN] test:1.9.9 -> test:2.0.0'

grep -Fxq '  IMAGE input (no matching Dockerfile)' "$WORK/output"
grep -Eq '^    \[WARN\] test:1\.9\.9 -> test:2\.0\.0$' "$WORK/output"
grep -Eq '^      Multi-platform pin: test:2\.0\.0@sha256:' "$WORK/output"
grep -Fq 'Multi-platform pin: test:2.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"
grep -Fq 'Platforms: linux/amd64 linux/arm64/v8' "$WORK/output"

if grep -q $'\033' "$WORK/output"; then
    printf 'FAIL: NO_COLOR output contains ANSI escapes\n'
    exit 1
fi

check_updates 'advisory updates succeed with warning annotation and summary' 'test:1.9.9' 0 \
    '[WARN] 1 image(s)' --advisory
OUTPUT_RUN_GROUPED=1 check_updates 'grouped version check status' 'test:2.0.0' 0 \
    '[OK] test:2.0.0: no newer stable version'

if [ "$(head -n 2 "$WORK/output")" != $'\n[RUN] Docker image version checks' ]; then
    printf 'FAIL: grouped version check status did not start after a blank line\n'
    cat "$WORK/output"
    exit 1
fi

GITHUB_ACTIONS=true GITHUB_STEP_SUMMARY="$WORK/advisory-summary" \
    check_updates 'hosted advisory warning is visible' 'test:1.9.9' 0 \
    '::warning file=' --advisory

grep -Fq 'Updates are advisory' "$WORK/advisory-summary"

check_updates 'invalid advisory option fails' 'test:1.9.9' 64 \
    'Unknown check-updates option' --unknown

check_updates 'duplicate advisory option fails' 'test:1.9.9' 64 \
    'accepts only the optional --advisory flag' --advisory --advisory

COLOR=always NO_COLOR='' check_updates 'updates use yellow' 'test:1.9.9' 1 $'\033[33m[WARN]\033[0m'

grep -Fq $'\033[33m[WARN]\033[0m 1 image(s)' "$WORK/output"

COLOR=always NO_COLOR='' check_updates 'up-to-date images use green' 'test:2.0.0' 0 $'\033[32m[OK]\033[0m'

check_updates 'up-to-date image' 'test:2.0.0' 0 '[OK] test:2.0.0: no newer stable version'

if grep -q 'Multi-platform pin:' "$WORK/output"; then
    printf 'FAIL: up-to-date image printed an update pin\n'
    exit 1
fi

check_updates 'advisory current image succeeds' 'test:2.0.0' 0 \
    'no newer stable version' --advisory

check_updates 'local version newer than registry' 'test:9.0.0' 0 'no newer stable version'

check_updates 'Docker Hub prefix and v prefix' 'docker.io/test:v1.0.0' 1 \
    'docker.io/test:v1.0.0 -> docker.io/test:v5.0.0'

grep -Fq '/repositories/library/test/tags/' "$TEST_REQUESTS"

check_updates 'namespaced repository' 'mlocati/test:1.0.0' 1 'mlocati/test:1.0.0 -> mlocati/test:2.0.0'

grep -Fq '/repositories/mlocati/test/tags/' "$TEST_REQUESTS"

check_updates 'GHCR successor version discovery' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'ghcr.io/mlocati/install-php-extensions:1.0.0 -> ghcr.io/mlocati/install-php-extensions:2.0.0'

check_updates 'unversioned image' 'test' 0 '[SKIP]'

check_updates 'floating version' 'test:1.9' 0 '[SKIP]'

check_updates 'prerelease version' 'test:1.9.9-rc1' 0 '[SKIP]'

grep -Fq '1 image version check(s) skipped' "$WORK/output"
[ ! -s "$TEST_REQUESTS" ]

check_updates 'unsupported registry' 'quay.io/owner/test:1.0.0' 1 'supports Docker Hub and GHCR only'

check_updates 'registry with port' 'localhost:5000/test:1.0.0' 1 'supports Docker Hub and GHCR only'

check_updates 'no matching variant' 'test:1.0.0-fpm-bookworm' 1 'no matching stable version tags found'

start_group 'Registry responses and pagination'
export TEST_GHCR_MODE=pagination

check_updates 'GHCR follows all pages' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'ghcr.io/mlocati/install-php-extensions:1.0.0 -> ghcr.io/mlocati/install-php-extensions:2.0.0'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 3 ]

export TEST_GHCR_MODE=cycle

check_updates 'GHCR pagination cycle fails' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'Repeated GHCR pagination URL'

export TEST_GHCR_MODE=bad-link

check_updates 'GHCR rejects cross-host pagination' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'pagination link'

export TEST_GHCR_MODE=token-failure

check_updates 'GHCR token failure' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'Could not obtain GHCR token'

export TEST_GHCR_MODE=failure

check_updates 'GHCR registry failure' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'Could not fetch GHCR tags'

export TEST_GHCR_MODE=invalid

check_updates 'GHCR malformed response' 'ghcr.io/mlocati/install-php-extensions:1.0.0' 1 \
    'Invalid GHCR tag response'

unset TEST_GHCR_MODE
export TEST_TAG_MODE=pagination

check_updates 'all pages, numeric sorting and exact variant' 'test:1.9.9-fpm-bookworm' 1 \
    'test:1.9.9-fpm-bookworm -> test:10.0.0-fpm-bookworm'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 2 ]

export TEST_TAG_MODE=cycle

check_updates 'multi-page pagination cycle' 'test:1.0.0' 1 'Repeated Docker Hub pagination URL'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 3 ]

export TEST_TAG_MODE=failure

check_updates 'registry failure' 'test:1.0.0' 1 'Could not fetch Docker Hub tags'

check_updates 'advisory registry failure still fails' 'test:1.0.0' 1 \
    'Could not fetch Docker Hub tags' --advisory

export TEST_TAG_MODE=invalid

check_updates 'malformed registry response' 'test:1.0.0' 1 'Invalid Docker Hub tag response'

export TEST_TAG_MODE=''
printf '{"next":"https://example.com/other","results":[]}\n' > "$TEST_TAGS"

check_updates 'unexpected pagination host' 'test:1.0.0' 1 'Unexpected Docker Hub pagination URL'

printf '{"next":"https://hub.docker.com/v2/repositories/library/test/tags/?page_size=100","results":[]}\n' > "$TEST_TAGS"

check_updates 'repeated pagination page' 'test:1.0.0' 1 'Repeated Docker Hub pagination URL'

start_group 'Dockerfile discovery'
write_tags 2.0.0

cat > "$WORK/Dockerfile" << 'EOF'
FROM test:1.0.0 AS php-upstream
FROM tools/installer:1.0.0 AS installer-upstream
FROM php-upstream AS maintenance
FROM php-upstream AS base
COPY --from=installer-upstream /bin/tool /bin/tool
FROM base AS development
FROM base AS production
EOF

check_updates 'centralized upstream stages and named tool copies' '' 1 \
    'tools/installer:1.0.0 -> tools/installer:2.0.0'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 2 ]

if grep -q 'registry-1.docker.io/v2/library/php-upstream\|registry-1.docker.io/v2/library/installer-upstream' "$TEST_REQUESTS"; then
    echo 'Internal stage names must not be queried as external images.' >&2
    exit 1
fi

cat > "$WORK/Dockerfile" << 'EOF'
FROM --platform=linux/amd64 test:1.0.0@sha256:aaaa AS base
COPY --from=tools/installer:1.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa /bin/tool /bin/tool
COPY --from=tools/installer:1.0.0 /bin/tool /bin/tool
FROM BASE AS development
COPY --from=base /bin/tool /bin/tool
COPY --from=0 /bin/tool /bin/tool
FROM scratch AS production
EOF
printf 'FROM test:1.0.0\n' > "$WORK/docker/nginx/Dockerfile"
printf 'FROM test:1.0.0\n' > "$WORK/docker/mariadb/Dockerfile"

check_updates 'default Dockerfile discovery, COPY tools and deduplication' '' 1 \
    'tools/installer:1.0.0 -> tools/installer:2.0.0'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 2 ]
grep -Fq '[WARN] 2 image(s) require attention' "$WORK/output"
awk '
    /^\[WARN\] [0-9]+ image\(s\)/ {
        if (previous != "") exit 1
        found = 1
    }
    { previous = $0 }
    END { if (!found) exit 1 }
' "$WORK/output"
grep -Fq 'test:1.0.0 -> test:2.0.0' "$WORK/output"
awk '
    /^  \.\/Dockerfile$/ { group = "root"; root++; next }
    /^  \.\/docker\/mariadb\/Dockerfile$/ { group = "mariadb"; mariadb++; next }
    /^  \.\/docker\/nginx\/Dockerfile$/ { group = "nginx"; nginx++; next }
    /test:1.0.0 -> test:2.0.0/ { updates[group]++ }
    /tools\/installer:1.0.0 -> tools\/installer:2.0.0/ {
        if (group != "root") exit 1
        tools++
    }
    END {
        if (root != 1 || mariadb != 1 || nginx != 1 || tools != 1 ||
            updates["root"] != 1 || updates["mariadb"] != 1 || updates["nginx"] != 1) exit 1
    }
' "$WORK/output"
status=0
make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 IMAGE= \
    docker-image-check-updates > "$WORK/output" 2>&1 || status=$?

[ "$status" -ne 0 ]
grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '  ./docker/mariadb/Dockerfile' "$WORK/output"
grep -Fxq '  ./docker/nginx/Dockerfile' "$WORK/output"
grep -Fxq '[WARN] 2 image(s) require attention: updates available' "$WORK/output"

make --no-print-directory APPLICATION_CONFIG=unused INSIDE_CONTAINER_RUNTIME=0 IMAGE= \
    docker-image-check-updates-advisory > "$WORK/output" 2>&1

grep -Fq '[WARN] 2 image(s)' "$WORK/output"
grep -Fq '[OK] Docker image version checks (advisory)' "$WORK/output"

status=0
TEST_TAG_MODE=failure make --no-print-directory APPLICATION_CONFIG=unused \
    INSIDE_CONTAINER_RUNTIME=0 IMAGE=test:1.0.0 docker-image-check-updates-advisory \
    > "$WORK/output" 2>&1 || status=$?

[ "$status" -ne 0 ]
grep -Fq 'Could not fetch Docker Hub tags' "$WORK/output"
grep -Fq '[FAIL] Docker image version checks (advisory)' "$WORK/output"

GITHUB_ACTIONS=true GITHUB_STEP_SUMMARY="$WORK/advisory-summary" \
    IMAGE='' bash "$SCRIPT" check-updates --advisory > "$WORK/output" 2>&1

grep -Fq '::warning file=Dockerfile,title=Docker image update available::' "$WORK/output"
grep -Fq '### Dockerfile: test:1.0.0' "$WORK/advisory-summary"
grep -Fq 'Multi-platform pin: tools/installer:2.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$WORK/output"

if grep -q 'SKIP\|FAIL' "$WORK/output"; then
    cat "$WORK/output"
    exit 1
fi

cat > "$WORK/Dockerfile" << 'EOF'
FROM \
    --platform=linux/amd64 \
    test:1.0.0 AS \
    base
COPY \
    # FROM ignored/comment:1.0.0

    --from=tools/installer:1.0.0 \
    /bin/tool /bin/tool
FROM \
    BASE AS final
COPY \
    --from=base /bin/tool /bin/tool
COPY \
    --from=0 /bin/tool /bin/tool
RUN printf "not an instruction" \
    COPY --from=ignored/tool:1.0.0
EOF

check_updates 'multiline FROM and COPY with comments and blank lines' '' 1 \
    'tools/installer:1.0.0 -> tools/installer:2.0.0'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 2 ]
grep -Fq 'test:1.0.0 -> test:2.0.0' "$WORK/output"

if grep -q 'ignored/\|SKIP\|FAIL' "$WORK/output"; then
    cat "$WORK/output"
    exit 1
fi

check_updates 'single image retains matching Dockerfiles' 'test:1.0.0' 1 \
    'docker/mariadb/Dockerfile'

grep -Fxq '  ./Dockerfile' "$WORK/output"
grep -Fxq '  ./docker/nginx/Dockerfile' "$WORK/output"
[ "$(wc -l < "$TEST_REQUESTS")" -eq 1 ]

if grep -q 'tools/installer' "$WORK/output"; then
    printf 'FAIL: single image filter included another image\n'
    exit 1
fi

start_group 'Registry lookup failures and retries'

for failure in digest manifest; do
    export TEST_DOCKER_FAILURE="$failure"

    COLOR=always NO_COLOR='' check_updates "update ${failure} lookup failure" 'test:1.0.0' 1 '[FAIL]'

    grep -Fq $'\033[31m[FAIL]\033[0m' "$WORK/output"
    grep -Fq '1 image check(s) failed; 1 image update(s) available' "$WORK/output"

    if grep -q 'Multi-platform pin:' "$WORK/output"; then
        printf 'FAIL: failed update printed a pin reference\n'
        exit 1
    fi
done

export TEST_DOCKER_FAILURE=''

for target in digest manifest; do
    export TEST_RETRY_TARGET="$target"
    export TEST_RETRY_FAILURES=2
    printf '0\n' > "$TEST_ATTEMPTS"
    : > "$TEST_RETRY_DELAYS"

    check_updates "${target} transient rate limit recovers" 'test:1.0.0' 1 \
        'Multi-platform pin: test:2.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

    [ "$(cat "$TEST_ATTEMPTS")" -eq 3 ]
    grep -Fq 'RETRY Registry request failed' "$WORK/output"
    grep -Fq "Run 'docker login docker.io'" "$WORK/output"
    awk '
        /Docker Hub returned 429/ { notified = 1 }
        /RETRY/ { if (!notified) exit 1; retried = 1 }
        END { if (!retried) exit 1 }
    ' "$WORK/output"
    [ "$(cat "$TEST_RETRY_DELAYS")" = $'5\n5\n5\n5\n5\n5' ]
    grep -Fq 'Starting registry request attempt 3/3' "$WORK/output"

    export TEST_RETRY_FAILURES=3
    printf '0\n' > "$TEST_ATTEMPTS"
    : > "$TEST_RETRY_DELAYS"

    check_updates "${target} persistent rate limit fails" 'test:1.0.0' 1 \
        "docker login docker.io"

    [ "$(cat "$TEST_ATTEMPTS")" -eq 3 ]
    [ "$(wc -l < "$TEST_RETRY_DELAYS")" -eq 6 ]
    grep -Fq '429 Too Many Requests' "$WORK/output"

    if grep -q 'Multi-platform pin:' "$WORK/output"; then
        printf 'FAIL: rate-limited lookup printed a pin\n'
        exit 1
    fi

    export TEST_RETRY_MESSAGE='manifest unknown: 404 Not Found'
    printf '0\n' > "$TEST_ATTEMPTS"
    : > "$TEST_RETRY_DELAYS"

    check_updates "${target} permanent error is not retried" 'test:1.0.0' 1 \
        '404 Not Found'

    [ "$(cat "$TEST_ATTEMPTS")" -eq 1 ]
    [ ! -s "$TEST_RETRY_DELAYS" ]

    unset TEST_RETRY_MESSAGE
done

start_group 'Update-pin validation'
unset TEST_RETRY_TARGET TEST_RETRY_FAILURES
export TEST_DIGEST=invalid

check_updates 'invalid update digest' 'test:1.0.0' 1 'Invalid index digest'

unset TEST_DIGEST

printf '%s\n' "$empty_index_manifest" > "$TEST_MANIFEST"

check_updates 'empty candidate index is skipped' 'test:1.0.0' 0 \
    '[WARN] test:2.0.0: index contains no runnable platforms; update skipped'

grep -Fq '[SKIP] 1 image version check(s) skipped' "$WORK/output"

if grep -Eq '\[FAIL\]|Multi-platform pin:|test:1.0.0 -> test:2.0.0' "$WORK/output"; then
    printf 'FAIL: empty candidate index was reported as a failure or valid update\n'
    exit 1
fi

: > "$WORK/advisory-summary"
GITHUB_ACTIONS=true GITHUB_STEP_SUMMARY="$WORK/advisory-summary" \
    check_updates 'advisory empty candidate index is skipped' 'test:1.0.0' 0 \
    'index contains no runnable platforms; update skipped' --advisory

grep -Fq '0 update(s), 0 failed check(s), 1 skipped check(s)' "$WORK/advisory-summary"

if grep -Eq '\[FAIL\]|::warning|Multi-platform pin:' "$WORK/output"; then
    printf 'FAIL: empty candidate produced a failure, update annotation, or pin\n'
    exit 1
fi

printf '%s\n' "$oci_multi_platform_manifest" > "$TEST_MANIFEST"
export TEST_EMPTY_IMAGE='test:2.0.0' TEST_CURRENT_MANIFEST="$empty_index_manifest"
printf 'FROM test:1.0.0\nCOPY --from=tools/installer:1.0.0 /bin/tool /bin/tool\n' > "$WORK/Dockerfile"
write_scratch_auxiliary_dockerfiles
: > "$WORK/advisory-summary"

GITHUB_ACTIONS=true GITHUB_STEP_SUMMARY="$WORK/advisory-summary" \
    check_updates 'advisory combines empty candidate with a valid update' '' 0 \
    'test:2.0.0: index contains no runnable platforms; update skipped' --advisory

grep -Fq 'tools/installer:1.0.0 -> tools/installer:2.0.0' "$WORK/output"
grep -Fq '1 update(s), 0 failed check(s), 1 skipped check(s)' "$WORK/advisory-summary"
grep -Fq '::warning file=Dockerfile' "$WORK/output"

if grep -Fq '[FAIL]' "$WORK/output"; then
    printf 'FAIL: empty candidate failed an advisory check with a valid update\n'
    exit 1
fi

unset TEST_EMPTY_IMAGE TEST_CURRENT_MANIFEST

rejected_update_names=(
    'single-platform image manifest'
    'index with only one supported platform'
    'malformed manifest JSON'
)
rejected_update_manifests=(
    "$single_platform_manifest"
    '{
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}},
            {"platform": {"os": "unknown", "architecture": "unknown"}}
        ]
    }'
    'invalid-json'
)

for index in "${!rejected_update_manifests[@]}"; do
    manifest=${rejected_update_manifests[$index]}
    printf '%s\n' "$manifest" > "$TEST_MANIFEST"

    check_updates "reject update: ${rejected_update_names[$index]}" 'test:1.0.0' 1 '[FAIL]'
    check_updates "advisory rejects update: ${rejected_update_names[$index]}" \
        'test:1.0.0' 1 '[FAIL]' --advisory

    if grep -q 'Multi-platform pin:' "$WORK/output"; then
        printf 'FAIL: rejected update printed a pin reference\n'
        exit 1
    fi
done

printf '%s\n' "$docker_multi_platform_manifest" > "$TEST_MANIFEST"

check_updates 'Docker manifest list update pin' 'test:1.0.0' 1 \
    'Multi-platform pin: test:2.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

start_group 'Aggregate results and empty discovery'
printf 'FROM quay.io/owner/test:1.0.0\nCOPY --from=tools/installer:1.0.0 /bin/tool /bin/tool\n' > "$WORK/Dockerfile"

check_updates 'lookup errors do not prevent remaining checks' '' 1 \
    'tools/installer:1.0.0 -> tools/installer:2.0.0'

check_updates 'advisory mixed updates and errors still fail' '' 1 \
    'image check(s) failed' --advisory

grep -Fq 'supports Docker Hub and GHCR only' "$WORK/output"

write_tags 1.0.0
printf 'FROM test:1.0.0\n' > "$WORK/Dockerfile"

check_updates 'all Dockerfiles up to date exit successfully' '' 0 'no newer stable version'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 1 ]

for file in Dockerfile docker/nginx/Dockerfile docker/mariadb/Dockerfile; do
    printf 'FROM scratch\n' > "$WORK/$file"
done

check_updates 'empty image discovery fails explicitly' '' 1 'No external Dockerfile images found'

start_group 'Applying minor/patch updates and digest refreshes'
export IMAGE=''
export TEST_TAG_MODE=''
export TEST_REQUIRE_PIN=1
write_tags 1.0.0 1.10.0 1.9.9 2.0.0 1.11.0-rc1 1.99.0-alpine
old_pin="test:1.0.0@sha256:$(printf 'b%.0s' {1..64})"
new_pin="test:1.10.0@sha256:$(printf 'a%.0s' {1..64})"

update_pins() {
    local name="$1" expected="$2" message="$3" status=0

    start_case "$name"

    : > "$TEST_REQUESTS"

    bash "$SCRIPT" update-pins "${@:4}" > "$WORK/output" 2>&1 || status=$?

    if [ "$status" -ne "$expected" ] || ! grep -Fq "$message" "$WORK/output"; then
        printf 'FAIL: %s: expected exit %s and "%s", got %s\n' \
            "$name" "$expected" "$message" "$status"
        cat "$WORK/output"
        exit 1
    fi
}

write_base_dockerfiles "$old_pin"

update_pins 'minor/patch updates preserve major and deduplicate lookups' 0 '3 Dockerfile(s) changed'

[ "$(wc -l < "$TEST_REQUESTS")" -eq 1 ]

for file in Dockerfile docker/nginx/Dockerfile docker/mariadb/Dockerfile; do
    grep -Fxq "FROM $new_pin AS base" "$file"
    grep -Fxq 'FROM base AS final' "$file"
done

update_pins 'idempotent updates make no changes' 0 '0 Dockerfile(s) changed'

write_scratch_auxiliary_dockerfiles
printf 'FROM ghcr.io/mlocati/install-php-extensions:1.0.0@%s\n' "${old_pin##*@}" > Dockerfile

update_pins 'GHCR pin updates preserve the major version' 0 '1 Dockerfile(s) changed'

grep -Fxq "FROM ghcr.io/mlocati/install-php-extensions:1.10.0@${new_pin##*@}" Dockerfile

write_scratch_auxiliary_dockerfiles
write_tags 8.5.12-fpm-bookworm 8.5.13-fpm-bookworm 8.6.1-fpm-bookworm 9.0.0-fpm-bookworm
printf 'FROM php:8.5.12-fpm-bookworm@%s AS php-upstream\n' "${old_pin##*@}" > Dockerfile

update_pins 'PHP patch is selected even when newer minor and major lines are available' 0 '1 Dockerfile(s) changed'

grep -Fxq "FROM php:8.5.13-fpm-bookworm@${new_pin##*@} AS php-upstream" Dockerfile

write_scratch_auxiliary_dockerfiles
write_tags 1.0.0 2.0.0
printf 'FROM %s\n' "$old_pin" > Dockerfile

update_pins 'same-tag digest drift is refreshed without major upgrade' 0 'Dockerfile(s) changed'

grep -Fxq "FROM test:1.0.0@${new_pin##*@}" Dockerfile

write_tags v1.0.0-bookworm v1.2.0-bookworm v2.0.0-bookworm v1.9.0-alpine
printf 'FROM test:v1.0.0-bookworm@%s\n' "${old_pin##*@}" > Dockerfile

update_pins 'version prefix and exact variant are preserved' 0 'Dockerfile(s) changed'

grep -Fxq "FROM test:v1.2.0-bookworm@${new_pin##*@}" Dockerfile

write_scratch_auxiliary_dockerfiles
printf 'FROM test:stable@%s\n' "${old_pin##*@}" > Dockerfile

update_pins 'floating tag receives only a digest refresh' 0 'Dockerfile(s) changed'

[ ! -s "$TEST_REQUESTS" ]
grep -Fxq "FROM test:stable@${new_pin##*@}" Dockerfile

write_tags 1.0.0 1.10.0 2.0.0
cat > Dockerfile << EOF
# FROM $old_pin
FROM \\
    --platform=linux/amd64 \\
    $old_pin AS base
COPY \\
    # Keep $old_pin in this comment.

    --from=$old_pin \\
    /bin/tool /bin/tool
FROM BASE AS final
COPY --from=base /bin/tool /bin/tool
COPY --from=0 /bin/tool /bin/tool
RUN echo $old_pin
EOF

update_pins 'continued FROM and COPY edits preserve comments and other instructions' 0 '1 Dockerfile(s) changed'

grep -Fxq "    $new_pin AS base" Dockerfile
grep -Fxq "    --from=$new_pin \\" Dockerfile
grep -Fxq "# FROM $old_pin" Dockerfile
grep -Fxq "    # Keep $old_pin in this comment." Dockerfile
grep -Fxq "RUN echo $old_pin" Dockerfile
grep -Fxq 'COPY --from=base /bin/tool /bin/tool' Dockerfile
grep -Fxq 'COPY --from=0 /bin/tool /bin/tool' Dockerfile

printf 'FROM %s\n' "$old_pin" > Dockerfile
printf 'FROM quay.io/owner/test:1.0.0@%s\n' "${old_pin##*@}" > docker/nginx/Dockerfile
before="$(sha256sum Dockerfile docker/nginx/Dockerfile)"

update_pins 'a later registry error prevents all file edits' 1 'supports Docker Hub and GHCR only'

[ "$before" = "$(sha256sum Dockerfile docker/nginx/Dockerfile)" ]

printf 'FROM scratch\n' > docker/nginx/Dockerfile

export TEST_CURRENT_MANIFEST='{
    "mediaType": "application/vnd.oci.image.index.v1+json",
    "manifests": [
        {"platform": {"os": "linux", "architecture": "amd64"}},
        {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
        {"platform": {"os": "linux", "architecture": "s390x"}}
    ]
}'
before="$(sha256sum Dockerfile)"

update_pins 'loss of an existing platform blocks updates' 1 'update would remove platform linux/s390x'

[ "$before" = "$(sha256sum Dockerfile)" ]

unset TEST_CURRENT_MANIFEST
export TEST_CURRENT_MANIFEST="$empty_index_manifest"

update_pins 'an empty current index cannot silently lose platform guarantees' 1 'current pin has no runnable platforms'

[ "$before" = "$(sha256sum Dockerfile)" ]

export TEST_CURRENT_MANIFEST='invalid-json'

update_pins 'malformed current manifest does not edit files' 1 'Could not inspect current platforms'

[ "$before" = "$(sha256sum Dockerfile)" ]

unset TEST_CURRENT_MANIFEST

for failure in digest manifest; do
    export TEST_DOCKER_FAILURE="$failure"

    update_pins "failed ${failure} resolution does not edit files" 1 '[FAIL]'

    [ "$before" = "$(sha256sum Dockerfile)" ]
done

unset TEST_DOCKER_FAILURE
export TEST_TAG_MODE=failure

update_pins 'failed tag discovery does not edit files' 1 'Could not fetch Docker Hub tags'

[ "$before" = "$(sha256sum Dockerfile)" ]

export TEST_TAG_MODE=invalid

update_pins 'malformed tag discovery does not edit files' 1 'Invalid Docker Hub tag response'

[ "$before" = "$(sha256sum Dockerfile)" ]

export TEST_TAG_MODE=''
export TEST_DIGEST=invalid

update_pins 'invalid update digest does not edit files' 1 'Invalid index digest'

[ "$before" = "$(sha256sum Dockerfile)" ]

unset TEST_DIGEST
printf '%s\n' "$single_platform_manifest" > "$TEST_MANIFEST"

update_pins 'single-platform candidate is rejected without editing files' 1 'single platform manifest'

[ "$before" = "$(sha256sum Dockerfile)" ]

printf '%s\n' "$empty_index_manifest" > "$TEST_MANIFEST"

update_pins 'empty candidate index is rejected without editing files' 1 'fewer than two distinct runnable platforms (none)'

[ "$before" = "$(sha256sum Dockerfile)" ]

update_pins 'unknown mutation option is rejected' 64 'accepts neither options nor IMAGE' --unknown

IMAGE=test:1.0.0 update_pins 'IMAGE is not accepted for bulk mutation' 64 'accepts neither options nor IMAGE'

printf 'FROM test:1.0.0\n' > Dockerfile

update_pins 'unpinned images are not automatically pinned' 1 'No tagged digest pins found'

grep -Fxq 'FROM test:1.0.0' Dockerfile

start_group 'Major reporting stays separate from automatic pin updates'
printf '%s\n' "$oci_multi_platform_manifest" > "$TEST_MANIFEST"
write_tags 1.0.0 1.10.0 2.0.0
printf 'FROM %s\n' "$old_pin" > Dockerfile

update_pins 'automatic update selects minor when a newer major exists' 0 '1 Dockerfile(s) changed'

grep -Fxq "FROM $new_pin" Dockerfile

before="$(sha256sum Dockerfile)"
: > "$GITHUB_STEP_SUMMARY"

COLOR=always NO_COLOR='' check_updates 'advisory reports major after minor update without changing files' '' 0 \
    'test:1.10.0 -> test:2.0.0' --advisory

[ "$before" = "$(sha256sum Dockerfile)" ]
grep -Fq 'test:1.10.0 -> test:2.0.0' "$GITHUB_STEP_SUMMARY"
grep -Fq 'Multi-platform pin: test:2.0.0@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' "$GITHUB_STEP_SUMMARY"
grep -Fq 'Platforms: linux/amd64 linux/arm64/v8' "$GITHUB_STEP_SUMMARY"
grep -Fq 'Major upgrades require manual review' "$GITHUB_STEP_SUMMARY"

if grep -q $'\033' "$GITHUB_STEP_SUMMARY"; then
    printf 'FAIL: advisory summary contains ANSI escapes\n'
    exit 1
fi

: > "$GITHUB_STEP_SUMMARY"

check_updates 'advisory current summary is explicit' 'test:2.0.0' 0 \
    'no newer stable version' --advisory

grep -Fq '0 update(s), 0 failed check(s), 0 skipped check(s)' "$GITHUB_STEP_SUMMARY"

: > "$GITHUB_STEP_SUMMARY"

check_updates 'advisory skipped summary is explicit' 'test:stable' 0 '[SKIP]' --advisory

grep -Fq '0 update(s), 0 failed check(s), 1 skipped check(s)' "$GITHUB_STEP_SUMMARY"

: > "$GITHUB_STEP_SUMMARY"

TEST_TAG_MODE=failure check_updates 'advisory lookup failures appear in summary and fail' 'test:1.10.0' 1 \
    'Could not fetch Docker Hub tags' --advisory

grep -Fq '0 update(s), 1 failed check(s), 0 skipped check(s)' "$GITHUB_STEP_SUMMARY"
grep -Fq 'Could not fetch Docker Hub tags' "$GITHUB_STEP_SUMMARY"
[ "$before" = "$(sha256sum Dockerfile)" ]
