#!/bin/bash

#
# Maintain multi-platform Docker image pins and build images for other
# platforms. See doc/DOCKER_MULTI_PLATFORM.md.
#
# Usage:
#   From the repository root on the Docker host, use the matching Make target
#   listed below (for example: make docker-image-check-updates).
#     make docker-image-check-updates-advisory
#     make docker-check-php-minor
#   Direct invocation from the repository root on the Docker host:
#     ./scripts/docker/docker-images.sh <command>
#
# Commands:
#   check-updates    Report newer stable image versions (Docker Hub and GHCR)
#   check-php-minor  Check the next stable PHP minor against locked dependencies
#   update-pins      Apply same-major stable updates and refresh pinned digests
#   digest           Show multi-platform index digest and pin reference for image
#   verify           Verify external FROM and COPY --from Dockerfile pins
#   platforms        Show platforms supported by the current buildx builder
#   setup-qemu       Install QEMU emulators for cross-platform builds
#   build            Build an image for a single platform and load it locally
#   push             Build a multi-platform image and push it to a registry
#
# Inputs:
#   IMAGE       Image reference (digest), or optional single image (check-updates)
#   PLATFORM    Single target platform, e.g. linux/arm64 (build)
#   PLATFORMS   Comma separated platforms (setup-qemu, push)
#   DOCKERFILE  Dockerfile path, e.g. Dockerfile (build, push)
#   TARGET      Build stage, defaults to the last stage (build, push)
#   TAG         Image tag to create (build, push)
#   BUILDER     buildx builder name for multi-platform builds (push)
#   DOCKER_VERIFY_WRAPPED  Set by Make to suppress duplicate success/failure outcomes
#
# Details:
#   Input values are prompted for only when running in an interactive terminal.
#   check-updates defaults to external FROM and COPY --from images in project
#   Dockerfiles. Its optional --advisory flag reports confirmed updates as
#   warnings with a successful exit status; the check does not change files.
#
# Requirements:
#   - docker with buildx plugin (host machine)
#   - jq
#   - curl (version discovery and pin updates)
#
# Callers:
#   Makefile:
#     - `docker-builder-platforms` target.
#     - `docker-image-check-updates` target.
#     - `docker-image-check-updates-advisory` target.
#     - `docker-check-php-minor` target, without --prepare.
#     - `docker-image-digest` target.
#     - `docker-image-verify-pins` target.
#     - `docker-setup-qemu` target.
#     - `docker-build-multi-platform` target.
#     - `docker-build-platform` target.
#     - `docker-image-update-pins` target.
#     - `test-docker-images` runs its offline regression fixture.
#   GitHub Actions:
#     - `.github/workflows/main.yml` runs `check-updates --advisory`.
#     - `.github/workflows/docker-image-updates.yml` runs pin updates,
#       verification and offline regressions through Make.
#

set -euo pipefail

# shellcheck source=scripts/output/command-output.sh
source "$(dirname "$0")/../output/command-output.sh"

RED=$OUTPUT_RED
GREEN=$OUTPUT_GREEN
YELLOW=$OUTPUT_YELLOW
NC=$OUTPUT_RESET
BOLD=''

if [ -n "$NC" ]; then BOLD=$'\033[1m'; fi

PINNED_DOCKERFILES=(Dockerfile docker/*/Dockerfile*)
VERIFY_DOCKERFILES=(
    Dockerfile
    docker/nginx/Dockerfile
    docker/mariadb/Dockerfile
)
PLATFORM_PATTERN='^linux/[a-z0-9]+(/v[0-9]+)?$'

# Internal update outcomes; public commands translate these to their CLI status.
readonly IMAGE_UPDATE_AVAILABLE=2
readonly IMAGE_UPDATE_SKIPPED=3
readonly IMAGE_UPDATE_PIN_FAILED=4

# Successful resolution publishes these together for reporting and update plans.
RESOLVED_PIN=''
RESOLVED_PLATFORMS=''

usage() {
    cat << EOF
Docker multi-platform image helper, see doc/DOCKER_MULTI_PLATFORM.md

Usage:
  $0 <command> [--advisory]

Commands:
  check-updates  Report newer stable image versions (Docker Hub and GHCR)
  check-php-minor Check the next stable PHP minor against locked dependencies
  update-pins    Apply minor/patch updates and digest refreshes to Dockerfiles
  digest         Show multi-platform index digest and pin reference for image
  verify         Verify that external FROM and COPY --from Dockerfile pins are
                 multi-platform and match their tags
  platforms      Show platforms that the current buildx builder supports
  setup-qemu     Install QEMU emulators for cross-platform builds
  build          Build image for a single platform and load it locally
  push           Build multi-platform image and push it to a registry

Inputs are read from environment variables. When a value is missing and the
script is run in an interactive terminal, the value is asked from the user.
check-updates defaults to external FROM and COPY --from images in Dockerfile
and docker/*/Dockerfile*. It reports stable versions, including major upgrades,
preserving the tag variant. It groups results by Dockerfile with verified multi-platform
pin references for updates. It requires curl, jq and Docker with buildx, and
changes no files. Exit status: 0 = no updates or errors, 1 = updates or errors,
69 = missing tools. Floating and prerelease tags are skipped explicitly.
Candidates with no runnable platforms are skipped with a warning.
With check-updates --advisory, confirmed updates produce warnings and exit 0;
lookup or other pin-validation errors still fail. Other commands do not use this flag.
check-php-minor builds the next stable PHP minor's development image locally
and checks the root and tool lockfiles without changing tracked files.
With --prepare, it uses the passing image to update the PHP pin and refresh
Composer metadata in the current checkout for a separate migration PR.
update-pins changes only existing tagged digest pins in project Dockerfiles.
It preserves the major version, variant, and all currently supported platforms.
Floating tags receive digest refreshes only. All lookups must succeed before
any file is changed. IMAGE and command options are not accepted by update-pins.

  IMAGE       Image reference (digest), or optional single image (check-updates)
  PLATFORM    Single target platform, e.g. linux/arm64 (build)
  PLATFORMS   Comma separated platforms (setup-qemu, push)
  DOCKERFILE  Dockerfile path, e.g. Dockerfile (build, push)
  TARGET      Build stage, defaults to the last stage (build, push)
  TAG         Image tag to create (build, push)
  BUILDER     buildx builder name for multi-platform builds (push)

Make targets:
  make docker-image-check-updates
  make docker-image-check-updates-advisory
  make docker-check-php-minor
  make docker-image-update-pins
  make docker-image-digest
  make docker-image-verify-pins
  make docker-builder-platforms
  make docker-setup-qemu
  make docker-build-platform
  make docker-build-multi-platform
EOF
}

# Join continued instructions while retaining their starting line. Track named
# stages case-insensitively so local FROM/COPY references are not treated as images.
# Optional "locations" mode prefixes each external reference with its start line.
dockerfile_images() {
    awk -v locations="${2:-}" '
        function emit(ref) {
            if (locations == "locations") printf "%d:", start
            print ref
        }
        {
            sub(/\r$/, "")
            if ($0 ~ /^[[:space:]]*(#|$)/) next
            if (instruction == "") start = NR
            if (sub(/\\[[:space:]]*$/, "")) {
                instruction = instruction $0
                next
            }
            $0 = instruction $0
            instruction = ""
        }
        toupper($1) == "FROM" {
            i = 2
            while ($i ~ /^--/) i++
            ref = $i
            if (!(tolower(ref) in stages) && tolower(ref) != "scratch") emit(ref)
            if (tolower($(i + 1)) == "as") stages[tolower($(i + 2))] = 1
        }
        toupper($1) == "COPY" {
            for (i = 2; i <= NF; i++) {
                if ($i ~ /^--from=/) {
                    ref = substr($i, 8)
                    if (!(tolower(ref) in stages) && ref !~ /^[0-9]+$/) emit(ref)
                    break
                }
            }
        }
    ' "$1"
}

# Fetch every page: Docker Hub orders tags by publication date, not version.
hub_tags() {
    local repository="$1" suffix="$2" page next
    local -A visited=()
    local endpoint="https://hub.docker.com/v2/repositories/${1}/tags/"
    local url="${endpoint}?page_size=100"

    if [ -n "$suffix" ]; then
        url+="&name=$(jq -rn --arg value "$suffix" '$value | @uri')"
    fi

    while [ -n "$url" ]; do
        if [ -n "${visited[$url]+set}" ]; then
            error "Repeated Docker Hub pagination URL for ${repository}"
            return 1
        fi

        visited[$url]=1

        if ! page="$(curl --fail --silent --show-error --retry 3 --connect-timeout 10 --max-time 60 "$url")"; then
            error "Could not fetch Docker Hub tags for ${repository}"
            return 1
        fi

        if ! jq -e '(.results | type == "array") and
            (all(.results[]; .name | type == "string")) and
            (.next == null or (.next | type == "string"))' > /dev/null <<< "$page"; then
            error "Invalid Docker Hub tag response for ${repository}"
            return 1
        fi

        jq -r '.results[].name' <<< "$page"
        next="$(jq -r '.next // empty' <<< "$page")"

        if [ -n "$next" ] && [[ "$next" != "$endpoint"?* ]]; then
            error "Unexpected Docker Hub pagination URL for ${repository}"
            return 1
        fi

        url="$next"
    done
}

ghcr_tags() (
    local repository="$1" token page headers link next query
    local endpoint="/v2/${repository}/tags/list"
    local url="https://ghcr.io${endpoint}?n=100"
    local -A visited=()

    if ! token="$(curl --fail --silent --show-error --retry 3 --connect-timeout 10 --max-time 60 \
        "https://ghcr.io/token?scope=repository:${repository}:pull" | jq -er '.token | strings | select(length > 0)')"; then
        error "Could not obtain GHCR token for ${repository}"
        return 1
    fi

    headers="$(mktemp)" || return 1
    trap 'rm -f "$headers"' EXIT

    while [ -n "$url" ]; do
        if [ -n "${visited[$url]+set}" ]; then
            error "Repeated GHCR pagination URL for ${repository}"
            return 1
        fi

        visited[$url]=1

        if ! page="$(curl --fail --silent --show-error --retry 3 --connect-timeout 10 --max-time 60 \
            --dump-header "$headers" -H "Authorization: Bearer $token" "$url")"; then
            error "Could not fetch GHCR tags for ${repository}"
            return 1
        fi

        if ! jq -e --arg repository "$repository" '.name == $repository and
            (.tags | type == "array") and (all(.tags[]; type == "string"))' > /dev/null <<< "$page"; then
            error "Invalid GHCR tag response for ${repository}"
            return 1
        fi

        jq -r '.tags[]' <<< "$page"
        link="$(awk 'tolower($0) ~ /^link:/ { sub(/\r$/, ""); print }' "$headers")"
        [ -n "$link" ] || break

        if [[ "$link" != *'<''/v2/'*'>; rel="next"' ]] || [[ "$link" == *$'\n'* ]]; then
            error "Invalid GHCR pagination link for ${repository}"
            return 1
        fi

        next="${link#*<}"
        next="${next%%>*}"
        query="${next#"$endpoint"?}"

        if [[ "$next" != "$endpoint"?* ]] || ! [[ "$query" =~ ^last=[a-zA-Z0-9_.%+-]+\&n=100$ ]]; then
            error "Unexpected GHCR pagination URL for ${repository}"
            return 1
        fi

        url="https://ghcr.io${next}"
    done
)

pin_resolution_error() {
    local message=$1 insufficient_platforms=${2:-fail}

    if [ "$insufficient_platforms" = skip ]; then
        error "$message" 2>&1
    else
        error "$message"
    fi
}

resolve_image_pin() {
    local image="$1" empty_index="${2:-fail}" digest raw type platforms

    if ! digest="$(inspect_image "$image" --format '{{.Manifest.Digest}}')"; then
        pin_resolution_error "Could not resolve index digest for ${image}: $(tail -n 1 <<< "$digest")" \
            "$empty_index"
        return 1
    fi

    if ! [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
        pin_resolution_error "Invalid index digest for ${image}: ${digest}" "$empty_index"
        return 1
    fi

    # Inspect the resolved digest so a moving tag cannot mismatch the printed pin.
    if ! raw="$(raw_manifest "${image}@${digest}")"; then
        pin_resolution_error "Could not inspect ${image}@${digest}: $(tail -n 1 <<< "$raw")" \
            "$empty_index"
        return 1
    fi

    if ! type="$(media_type "$raw")" || ! platforms="$(image_platforms "$raw")"; then
        pin_resolution_error "Invalid image manifest for ${image}@${digest}" "$empty_index"
        return 1
    fi

    if ! is_index "$type"; then
        pin_resolution_error "${image}: single platform manifest, no multi-platform pin available" \
            "$empty_index"
        return 1
    fi

    if [[ "$platforms" != *" "* ]]; then
        if [ "$empty_index" = skip ] && [ -z "$platforms" ]; then
            return "$IMAGE_UPDATE_SKIPPED"
        fi

        error "${image}: index contains fewer than two distinct runnable platforms (${platforms:-none})"
        return 1
    fi

    RESOLVED_PIN="${image}@${digest}"
    RESOLVED_PLATFORMS="$platforms"
}

update_pin_reference() {
    local status=0

    resolve_image_pin "$1" "${2:-fail}" || status=$?
    [ "$status" -eq 0 ] || return "$status"

    printf '  Multi-platform pin: %s\n' "$RESOLVED_PIN"
    printf '  Platforms: %s\n' "$RESOLVED_PLATFORMS"
}

# Returns a tag on stdout, or IMAGE_UPDATE_SKIPPED for unsupported version tags.
latest_image_tag() {
    local image="${1%@*}" repository tag suffix prefix current tags latest first registry=hub
    local scope="${2:-all}"
    local pattern='^(v?)((0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*))(-[a-zA-Z0-9_.-]+)?$'

    if [[ "${image##*/}" != *:* ]]; then
        warning "SKIP" "${image}: no explicit version tag" >&2
        return "$IMAGE_UPDATE_SKIPPED"
    fi

    repository="${image%:*}"
    tag="${image##*:}"

    if ! [[ "$tag" =~ $pattern ]]; then
        warning "SKIP" "${image}: tag is not a full stable semantic version with an optional variant" >&2
        return "$IMAGE_UPDATE_SKIPPED"
    fi

    prefix="${BASH_REMATCH[1]}"
    current="${BASH_REMATCH[2]}"
    suffix="${BASH_REMATCH[6]}"

    if [[ "$suffix" =~ ^-(alpha|beta|rc|RC|preview|dev)([0-9.-]|$) ]]; then
        warning "SKIP" "${image}: prerelease tag" >&2
        return "$IMAGE_UPDATE_SKIPPED"
    fi

    case "$repository" in
        docker.io/*) repository="${repository#docker.io/}" ;;
        index.docker.io/*) repository="${repository#index.docker.io/}" ;;
        ghcr.io/*)
            repository="${repository#ghcr.io/}"
            registry=ghcr
            ;;
    esac

    first="${repository%%/*}"

    if [ "$registry" = ghcr ]; then
        if ! [[ "$repository" =~ ^[a-z0-9_-]+(/[a-z0-9_.-]+)+$ ]]; then
            error "${image}: invalid GHCR repository" >&2
            return 1
        fi

        if ! tags="$(ghcr_tags "$repository" 2>&1)"; then
            printf '%s\n' "$tags" >&2
            return 1
        fi
    else
        if [[ "$repository" == */* ]] && [[ "$first" == *.* || "$first" == *:* || "$first" = localhost ]]; then
            error "${image}: version lookup supports Docker Hub and GHCR only" >&2
            return 1
        fi

        [[ "$repository" == */* ]] || repository="library/${repository}"

        if ! [[ "$repository" =~ ^[a-z0-9_-]+/[a-z0-9_.-]+$ ]]; then
            error "${image}: invalid Docker Hub repository" >&2
            return 1
        fi

        if ! tags="$(hub_tags "$repository" "$suffix" 2>&1)"; then
            printf '%s\n' "$tags" >&2
            return 1
        fi
    fi

    latest="$(
        jq -Rrs \
            --arg suffix "$suffix" \
            --arg prefix "$prefix" \
            --arg scope "$scope" \
            --arg current "$current" '
            ($current | split(".") | map(tonumber)) as $installed |
            [
                split("\n")[] |
                capture("^(?<prefix>v?)(?<version>(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*))(?<suffix>-[a-zA-Z0-9_.-]+)?$") |
                select(.prefix == $prefix and (.suffix // "") == $suffix) |
                {version: .version, parts: (.version | split(".") | map(tonumber))} |
                select($scope == "all" or .parts[0] == $installed[0]) |
                select($scope != "patch" or .parts[1] == $installed[1]) |
                select($scope != "next-minor" or .parts[1] == $installed[1] or .parts[1] == ($installed[1] + 1))
            ]
            | sort_by(.parts)
            | last
            | if $scope == "next-minor" and .parts[1] == $installed[1]
                then $current else .version // empty end
        ' <<< "$tags"
    )" || return 1

    if [ -z "$latest" ]; then
        error "${image}: no matching stable version tags found" >&2
        return 1
    fi

    if jq -en --arg current "$current" --arg latest "$latest" \
        '($latest | split(".") | map(tonumber)) > ($current | split(".") | map(tonumber))' > /dev/null; then
        printf '%s:%s%s%s\n' "${image%:*}" "$prefix" "$latest" "$suffix"
    else
        printf '%s\n' "$image"
    fi
}

# Returns 0 for current, 1 for lookup failure, or a named IMAGE_UPDATE_* outcome.
check_image_update() {
    local image="${1%@*}" latest pin_output status=0

    latest="$(latest_image_tag "$image" 2>&1)" || status=$?

    if [ "$status" -ne 0 ]; then
        printf '%s\n' "$latest"
        return "$status"
    fi

    if [ "$latest" != "$image" ]; then
        pin_output="$(update_pin_reference "$latest" skip)" || status=$?

        if [ "$status" -eq "$IMAGE_UPDATE_SKIPPED" ]; then
            warning "WARN" "${latest}: index contains no runnable platforms; update skipped"
            return "$IMAGE_UPDATE_SKIPPED"
        fi

        warning "WARN" "${image} -> ${latest}"
        printf '%s\n' "$pin_output"
        [ "$status" -eq 0 ] || return "$IMAGE_UPDATE_PIN_FAILED"

        return "$IMAGE_UPDATE_AVAILABLE"
    else
        info "OK" "${image}: no newer stable version"
    fi
}

# Resolve one candidate while preserving every runnable platform of the old pin.
# Publishes RESOLVED_PIN and RESOLVED_PLATFORMS through resolve_image_pin.
resolve_pin_update() {
    local ref=$1 image candidate status=0 scope=minor

    image="${ref%@*}"

    case "${image%:*}" in
        php|library/php|docker.io/php|docker.io/library/php|index.docker.io/php|index.docker.io/library/php)
            scope='patch'
            ;;
    esac

    candidate="$(latest_image_tag "$image" "$scope")" || status=$?

    case "$status" in
        0) ;;
        "$IMAGE_UPDATE_SKIPPED")
            candidate="$image"
            ;;
        *)
            return "$status"
            ;;
    esac

    resolve_image_pin "$candidate" || return 1
    require_preserved_platforms "$ref" "$candidate"
}

require_preserved_platforms() {
    local ref=$1 candidate=$2 raw platforms platform

    if ! raw="$(raw_manifest "$ref")" || ! platforms="$(image_platforms "$raw")"; then
        error "Could not inspect current platforms for ${ref}"
        return 1
    fi

    if [ -z "$platforms" ]; then
        error "${ref}: current pin has no runnable platforms to preserve"
        return 1
    fi

    for platform in $platforms; do
        if [[ " $RESOLVED_PLATFORMS " != *" $platform "* ]]; then
            error "${candidate}: update would remove platform ${platform}"
            return 1
        fi
    done
}

php_minor_result() {
    printf 'PHP minor readiness: %s\n' "$1"
    github_summary "" "**Result: $1**" ""
}

check_candidate_composer() {
    local image=$1 manifest project report status reason blocked=0 incomplete=0
    local -a manifests=(composer.json)

    shopt -s nullglob
    manifests+=(tools/*/composer.json)

    if [ "${#manifests[@]}" -lt 2 ]; then
        error "No Composer tool manifests found"
        return 2
    fi

    github_summary '| Composer project | Platform requirements |' '| --- | --- |'

    for manifest in "${manifests[@]}"; do
        project="$(dirname "$manifest")"

        if [ ! -f "$manifest" ] || [ ! -f "${manifest%.json}.lock" ]; then
            error "Missing manifest or lockfile for ${project}"
            github_summary "| \`${project}\` | Check failed: missing manifest or lockfile |"
            incomplete=1
            continue
        fi

        status=0
        printf '\nChecking locked platform requirements for %s\n' "$project"
        report="$(docker run --rm --pull=never --network none \
            -e XDEBUG_MODE=off -e COMPOSER_ALLOW_XDEBUG=1 --entrypoint composer \
            "$image" --working-dir="/app/$project" --no-interaction --no-plugins --no-scripts \
            check-platform-reqs --lock --format=json)" || status=$?
        printf '%s\n' "$report"

        if [ "$status" -eq 0 ] &&
            jq -e 'type == "array" and any(.[]; .name == "php") and all(.[]; .status == "success")' \
                > /dev/null <<< "$report"; then
            github_summary "| \`${project}\` | Passed |"
        elif [[ "$status" == 1 || "$status" == 2 ]] &&
            jq -e 'any(.[]; .status == "failed" or .status == "missing")' > /dev/null <<< "$report"; then
            reason="$(jq -r '
                [.[] | select(.status == "failed" or .status == "missing") |
                    "\(.name // "platform requirement") (\(.status))" +
                    (if .failed_requirement.source then ": \(.failed_requirement.source) requires \(.failed_requirement.constraint)" else "" end)
                ] | join("; ") | .[0:400] | @html | gsub("[|]"; "&#124;") | gsub("[\r\n]"; " ")
            ' <<< "$report")"
            github_summary "| \`${project}\` | Blocked: <code>${reason}</code> (see job log) |"
            blocked=1
        else
            error "Composer platform check for ${project} did not complete (exit ${status})"
            github_summary "| \`${project}\` | Check failed: see the job log |"
            incomplete=1
        fi
    done

    [ "$incomplete" -eq 0 ] || return 2
    return "$blocked"
}

prepare_php_minor() {
    local work=$1 image=$2 manifest parity_result
    local -a manifests=(composer.json tools/*/composer.json)

    cp Dockerfile "$work/original"
    mkdir "$work/proposal"
    cp "$work/Dockerfile" "$work/proposal/Dockerfile"

    for manifest in "${manifests[@]}"; do
        mkdir -p "$work/proposal/$(dirname "$manifest")"
        cp "$manifest" "${manifest%.json}.lock" "$work/proposal/$(dirname "$manifest")/"
    done

    if ! docker run --rm --pull=never -i --user "$(id -u):$(id -g)" \
        -e COMPOSER_HOME=/tmp/composer -e XDEBUG_MODE=off -e COMPOSER_ALLOW_XDEBUG=1 \
        --mount "type=bind,source=${work}/proposal,target=/proposal" --workdir /proposal \
        --entrypoint bash "$image" /app/scripts/sync-composer-php.sh --next-minor < "$work/original"; then
        github_summary "Composer could not refresh or validate the lockfiles without changing packages. No PHP migration PR will be submitted."
        return 1
    fi

    if ! verify_tag_parity Dockerfile "" "$RESOLVED_PIN"; then
        github_summary "The tested PHP pin no longer verifies: ${parity_result}."
        return 1
    fi

    cp "$work/proposal/Dockerfile" Dockerfile

    for manifest in "${manifests[@]}"; do
        cp "$work/proposal/$manifest" "$work/proposal/${manifest%.json}.lock" "$(dirname "$manifest")/"
    done
}

command_check_php_minor() (
    local current candidate work image status=0 prepare=false summary_error
    local php_pin_pattern='^FROM (php:[0-9]+\.[0-9]+\.[0-9]+-[a-zA-Z0-9_.-]+@sha256:[a-f0-9]{64}) AS php-upstream$'

    github_summary '## PHP minor readiness' ''
    trap 'if [ "$?" -ne 0 ]; then php_minor_result "Check failed"; fi' EXIT

    if [[ "$#" == 1 && "$1" == --prepare ]]; then
        prepare=true
    elif [ "$#" -ne 0 ]; then
        error "check-php-minor accepts only --prepare"
        return 64
    fi

    if [ -n "${IMAGE:-}" ]; then
        error "check-php-minor does not accept IMAGE"
        return 64
    fi

    require_docker

    if ! command -v curl > /dev/null 2>&1; then
        error "curl command not found, install it first"
        return 69
    fi

    current="$(sed -nE "s/${php_pin_pattern}/\1/p" Dockerfile)"

    if [[ -z "$current" || "$current" == *$'\n'* ]]; then
        error "Expected exactly one pinned php-upstream image in Dockerfile"
        return 1
    fi

    github_summary "Current: \`${current%@*}\`" ""
    candidate="$(latest_image_tag "$current" next-minor)"

    if [ "$candidate" = "${current%@*}" ]; then
        php_minor_result "Not available"
        return 0
    fi

    github_summary "Candidate: \`${candidate}\`" ""
    resolve_image_pin "$candidate"
    github_summary "Pin: \`${RESOLVED_PIN}\`" "" "Platforms: \`${RESOLVED_PLATFORMS}\`" ""
    require_preserved_platforms "$current" "$candidate"

    docker info --format '{{.ServerVersion}}' > /dev/null
    work="$(mktemp -d)"
    image="symfony-php-minor-readiness:${work##*/}"
    trap 'status=$?
        if [ "$status" -ne 0 ]; then php_minor_result "Check failed"; fi
        if docker image inspect "$image" > /dev/null 2>&1; then docker image rm "$image"; fi
        find "$work" -depth -delete' EXIT

    # Use the project build context without rewriting the checked-out PHP pin.
    sed -E "s|${php_pin_pattern}|FROM ${RESOLVED_PIN} AS php-upstream|" Dockerfile > "$work/Dockerfile"

    if ! docker buildx build --progress plain --file - --target development --load --tag "$image" . \
        < "$work/Dockerfile" 2>&1 | tee "$work/build.log"; then
        php_minor_result "Blocked: candidate development image did not build (see job log)"
        summary_error="$(awk '
            /(^|[[:space:]])(fatal )?error:/ {
                line = $0
                sub(/^#[0-9]+ [0-9.]+ /, "", line)
                if (!seen[line]++ && count++ < 5) print substr(line, 1, 500)
            }
            /(^ERROR:|^#[0-9]+ ERROR:)/ { last = $0 }
            END { if (!count && last != "") print substr(last, 1, 500) }
        ' "$work/build.log")"

        if [ -n "$summary_error" ]; then
            github_summary "Reason: <code>$(head -n 1 <<< "$summary_error" | jq -Rr '@html')</code>" ""
            github_summary "<pre>$(jq -Rr '@html' <<< "$summary_error")</pre>" ""
        fi
        github_summary "Composer checks did not run."
        return 0
    fi

    check_candidate_composer "$image" || status=$?

    case "$status" in
        0)
            if [ "$prepare" = true ]; then
                prepare_php_minor "$work" "$image"

                if [ -n "${GITHUB_OUTPUT:-}" ]; then
                    printf 'prepared=true\ncandidate=%s\n' "$candidate" >> "$GITHUB_OUTPUT"
                fi
                php_minor_result "Prepared for a migration PR"
            else
                php_minor_result "Ready for a migration PR"
            fi
            github_summary "Locked platform requirements passed. Application tests and the production build still need PR CI."
            ;;
        1) php_minor_result "Blocked: locked platform requirements are not satisfied" ;;
        *) return 1 ;;
    esac
)

# Populate command_update_pins' dynamically scoped pin_update_plans array.
plan_pin_updates() {
    local file location ref count=0
    local -A resolved_pins=()

    for file in "${PINNED_DOCKERFILES[@]}"; do
        [ -f "$file" ] || continue

        while IFS=: read -r location ref; do
            if ! [[ "$ref" =~ ^[^@]+:[^/@]+@sha256:[a-f0-9]{64}$ ]]; then
                warning SKIP "${file}: ${ref}: not an existing tagged digest pin"
                continue
            fi

            count=$((count + 1))

            if [ -z "${resolved_pins[$ref]+set}" ]; then
                resolve_pin_update "$ref" || return $?

                resolved_pins[$ref]="$RESOLVED_PIN"
            fi

            if [ "$ref" != "${resolved_pins[$ref]}" ]; then
                # Each plan row is instruction start line, old pin, new pin (tab-separated).
                pin_update_plans[$file]+="${location}"$'\t'"${ref}"$'\t'"${resolved_pins[$ref]}"$'\n'
                info UPDATE "${file}: ${ref} -> ${resolved_pins[$ref]}"
            fi
        done < <(dockerfile_images "$file" locations)
    done

    if [ "$count" -eq 0 ]; then
        error "No tagged digest pins found; run from the project root"
        return 1
    fi
}

# Apply command_update_pins' plans after all registry lookups have succeeded.
apply_pin_updates() {
    local file temporary

    for file in "${PINNED_DOCKERFILES[@]}"; do
        [ -n "${pin_update_plans[$file]:-}" ] || continue

        temporary="$(mktemp "${file}.XXXXXX")"

        if ! awk -v updates="${pin_update_plans[$file]}" '
            BEGIN {
                n = split(updates, rows, "\n")
                for (i = 1; i <= n; i++) {
                    if (rows[i] == "") continue

                    split(rows[i], columns, "\t")
                    old[columns[1]] = columns[2]
                    new[columns[1]] = columns[3]
                    expected++
                }
            }
            NR in old { start = NR }
            start && $0 !~ /^[[:space:]]*(#|$)/ {
                rest = $0
                offset = 0
                while (match(rest, /[^ \t\r]+/)) {
                    token = substr(rest, RSTART, RLENGTH)
                    replacement = ""

                    if (token == old[start]) replacement = new[start]
                    if (token == "--from=" old[start]) replacement = "--from=" new[start]

                    if (replacement != "") {
                        $0 = substr($0, 1, offset + RSTART - 1) replacement \
                            substr($0, offset + RSTART + RLENGTH)
                        changed++
                        break
                    }

                    offset += RSTART + RLENGTH - 1
                    rest = substr(rest, RSTART + RLENGTH)
                }
                if ($0 !~ /\\[[:space:]]*$/) start = 0
            }
            { print }
            END {
                if (changed != expected) exit 1
            }
        ' "$file" > "$temporary"; then
            rm -f "$temporary"
            error "Could not rewrite image instructions in ${file}"
            return 1
        fi

        chmod --reference="$file" "$temporary"
        mv "$temporary" "$file"
    done
}

command_update_pins() {
    local -A pin_update_plans=()

    if [ "$#" -ne 0 ] || [ -n "${IMAGE:-}" ]; then
        error "update-pins accepts neither options nor IMAGE"
        return 64
    fi

    require_docker

    if ! command -v curl > /dev/null 2>&1; then
        error "curl command not found, install it first"
        return 69
    fi

    output_status RUN 'Resolving minor/patch image updates and digest refreshes'

    plan_pin_updates
    apply_pin_updates

    output_result OK "Docker image pins resolved; ${#pin_update_plans[@]} Dockerfile(s) changed"
}

command_check_updates() {
    local file image references tool heading="" issues=0 updates=0 skipped=0 status=0
    local summary_details=""
    local advisory=false
    local -A seen=() results=()

    case "$#" in
        0) ;;
        1)
            if [ "$1" != "--advisory" ]; then
                error "Unknown check-updates option '$1'"
                return 64
            fi
            advisory=true
            ;;
        *)
            error "check-updates accepts only the optional --advisory flag"
            return 64
            ;;
    esac

    if [ "${OUTPUT_RUN_GROUPED:-0}" = 1 ]; then
        printf '\n' >&2
    fi
    output_status RUN 'Docker image version checks'

    require_docker

    for tool in curl jq; do
        if ! command -v "$tool" > /dev/null 2>&1; then
            error "${tool} command not found, install it first"
            return 69
        fi
    done

    references=""

    for file in "${PINNED_DOCKERFILES[@]}"; do
        [ -f "$file" ] || continue

        while IFS= read -r image; do
            image="${image%@*}"

            if [ -n "${IMAGE:-}" ] && [ "$image" != "${IMAGE%@*}" ]; then
                continue
            fi

            references+="${file}"$'\t'"${image}"$'\n'
        done < <(dockerfile_images "$file")
    done

    if [ -n "${IMAGE:-}" ] && [ -z "$references" ]; then
        references="IMAGE input (no matching Dockerfile)"$'\t'"${IMAGE%@*}"
    fi

    references="${references%$'\n'}"

    if [ -z "$references" ]; then
        error "No external Dockerfile images found; run from the project root or set IMAGE"
        return 1
    fi

    while IFS=$'\t' read -r file image; do
        [ -z "${seen[$file|$image]+set}" ] || continue

        seen[$file|$image]=1

        if [ "$heading" != "$file" ]; then
            [ -z "$heading" ] || printf '\n'
            if [ "$file" = 'IMAGE input (no matching Dockerfile)' ]; then
                printf '  %s%s%s\n' "$BOLD" "$file" "$NC"
            else
                printf '  %s./%s%s\n' "$BOLD" "$file" "$NC"
            fi
            heading="$file"
        fi

        if [ -z "${results[$image]+set}" ]; then
            status=0
            results[$image]="$(check_image_update "$image")" || status=$?

            case "$status" in
                0) ;;
                "$IMAGE_UPDATE_AVAILABLE")
                    updates=$((updates + 1))

                    if [ "$advisory" = true ]; then
                        github_annotation warning "$file" "" "Docker image update available" \
                            "${image}: a newer stable multi-platform image is available; see the check output for its verified pin."
                    fi
                    ;;
                "$IMAGE_UPDATE_PIN_FAILED")
                    updates=$((updates + 1))
                    issues=$((issues + 1))
                    ;;
                "$IMAGE_UPDATE_SKIPPED")
                    skipped=$((skipped + 1))
                    ;;
                *)
                    issues=$((issues + 1))
                    ;;
            esac
        fi

        printf '%s\n' "${results[$image]}" | sed 's/^/    /'

        if [ "$advisory" = true ]; then
            summary_details+="### ${file}: ${image}"$'\n\n```text\n'
            summary_details+="$(printf '%s\n' "${results[$image]}" | sed $'s/\033\\[[0-9;]*m//g')"
            summary_details+=$'\n```\n\n'
        fi
    done <<< "$references"

    if [ "$advisory" = true ]; then
        github_summary "## Docker image maintenance" "" \
            "Stable version report including major upgrades. Major upgrades require manual review; update-pins applies only minor/patch updates and digest refreshes." "" \
            "Updates are advisory. ${updates} update(s), ${issues} failed check(s), ${skipped} skipped check(s). No files were changed by this check." "" \
            "$summary_details"
    fi

    if [ "$issues" -gt 0 ]; then
        output_outcome FAIL "$issues image check(s) failed; $updates image update(s) available"
        return 1
    elif [ "$updates" -gt 0 ]; then
        output_outcome WARN "$updates image(s) require attention: updates available"

        if [ "$advisory" = true ]; then
            return 0
        fi

        return 1
    elif [ "$skipped" -gt 0 ]; then
        output_outcome SKIP "$skipped image version check(s) skipped; no updates found among completed checks"
    else
        output_outcome OK 'Image version checks completed; no updates available'
    fi
}

error() {
    output_status FAIL "$1"
}

info() {
    printf '%s[%s]%s %s\n' "$GREEN" "$1" "$NC" "$2"
}

warning() {
    local status=$1

    case "$status" in SKIP) ;; *) status=WARN ;; esac

    printf '%s[%s]%s %s\n' "$YELLOW" "$status" "$NC" "$2"
}

# Read value from environment variable or ask it from the user.
# Usage: ask <variable name> <question> [default value]
ask() {
    local name="$1"
    local question="$2"
    local default="${3:-}"
    local value="${!name:-}"

    if [ -z "$value" ]; then
        if [ ! -t 0 ]; then
            if [ -n "$default" ]; then
                value="$default"
            else
                error "${name} is required (e.g. make <target> ${name}=...)"
                exit 64
            fi
        else
            if [ -n "$default" ]; then
                read -r -p "${question} [${default}]: " value
            else
                read -r -p "${question}: " value
            fi

            value="${value:-$default}"
        fi
    fi

    value="$(printf '%s' "$value" | tr -d '[:space:]')"

    if [ -z "$value" ]; then
        error "${name} cannot be empty"
        exit 64
    fi

    printf -v "$name" '%s' "$value"
}

confirm() {
    local answer

    if [ ! -t 0 ]; then
        error "Confirmation required, run this command in an interactive terminal"
        exit 64
    fi

    read -r -p "${YELLOW}$1 [y/N]${NC} " answer

    [ "$answer" = "y" ] || [ "$answer" = "Y" ]
}

validate_platforms() {
    local platform
    local list

    IFS=',' read -r -a list <<< "$1"

    for platform in "${list[@]}"; do
        if ! [[ "$platform" =~ $PLATFORM_PATTERN ]]; then
            error "Invalid platform '${platform}', expected format like 'linux/arm64'"
            exit 64
        fi
    done
}

require_docker() {
    if ! command -v docker > /dev/null 2>&1; then
        error "docker command not found, run this command on the host machine"
        exit 69
    fi

    if ! docker buildx version > /dev/null 2>&1; then
        error "docker buildx plugin is not available"
        exit 69
    fi

    if ! command -v jq > /dev/null 2>&1; then
        error "jq command not found, install it first"
        exit 69
    fi
}

# Retries transient registry errors (rate limit, timeouts, server errors).
# Prints inspection output on success, or registry error on failure.
inspect_image() {
    local attempt output delay remaining hint rate_limit_notified=0

    for attempt in 1 2 3; do
        if output="$(docker buildx imagetools inspect "$@" 2>&1)"; then
            printf '%s' "$output"
            return 0
        fi

        if [ "$rate_limit_notified" -eq 0 ] && grep -qiE '429|toomanyrequests' <<< "$output"; then
            warning "RATE LIMIT" "Docker Hub returned 429 Too Many Requests. Run 'docker login docker.io' or wait for the limit to reset; CI should authenticate before running this check." >&2
            rate_limit_notified=1
        fi

        if [ "$attempt" -eq 3 ] || ! grep -qiE '429|toomanyrequests|timeout|EOF|50[0-9] ' <<< "$output"; then
            break
        fi

        delay=$((attempt * 10))
        hint=""

        if [ "$rate_limit_notified" -eq 1 ]; then
            hint=" Press Ctrl+C to stop, then run 'docker login docker.io'."
        fi

        for ((remaining = delay; remaining > 0; remaining -= 5)); do
            printf '  %sRETRY%s Registry request failed; attempt %s/3 in %ss.%s\n' \
                "$YELLOW" "$NC" "$((attempt + 1))" "$remaining" "$hint" >&2
            sleep 5 || return $?
        done

        printf '  %sRETRY%s Starting registry request attempt %s/3\n' \
            "$YELLOW" "$NC" "$((attempt + 1))" >&2
    done

    printf '%s\n' "$output"
    return 1
}

raw_manifest() {
    inspect_image --raw "$1"
}

github_escape_data() {
    local value="$1"

    value="${value//%/%25}"
    value="${value//$'\r'/%0D}"
    value="${value//$'\n'/%0A}"

    printf '%s' "$value"
}

github_escape_property() {
    local value

    value="$(github_escape_data "$1")"
    value="${value//:/%3A}"
    value="${value//,/%2C}"

    printf '%s' "$value"
}

# Emit GitHub Actions annotation, shown inline in pull request diffs.
# Usage: github_annotation <error|warning> <file> <line or empty> <title> <message>
github_annotation() {
    local properties

    [ "${GITHUB_ACTIONS:-}" = "true" ] || return 0

    properties="file=$(github_escape_property "$2")"
    [ -n "$3" ] && properties+=",line=$3"
    properties+=",title=$(github_escape_property "$4")"

    printf '::%s %s::%s\n' "$1" "$properties" "$(github_escape_data "$5")"
}

# Append markdown to GitHub Actions job summary.
github_summary() {
    [ -n "${GITHUB_STEP_SUMMARY:-}" ] || return 0

    printf '%s\n' "$@" >> "$GITHUB_STEP_SUMMARY"
}

media_type() {
    jq -r 'if .manifests then (.mediaType // "application/vnd.oci.image.index.v1+json") else (.mediaType // "application/vnd.oci.image.manifest.v1+json") end' <<< "$1"
}

image_platforms() {
    jq -r '[.manifests[]?
        | select(.annotations["vnd.docker.reference.type"] != "attestation-manifest")
        | .platform
        | select((.os | type) == "string" and (.architecture | type) == "string")
        | select(.os != "" and .os != "unknown" and .architecture != "" and .architecture != "unknown")
        | .os + "/" + .architecture + (if .variant then "/" + .variant else "" end)]
        | unique
        | join(" ")' <<< "$1"
}

is_index() {
    case "$1" in
        *index*|*manifest.list*) return 0 ;;
        *) return 1 ;;
    esac
}

native_color_enabled() {
    [ -z "${NO_COLOR:-}" ] && {
        [ "${NATIVE_COLOR:-}" = always ] ||
        { [ -z "${NATIVE_COLOR+x}" ] && {
            [ "${COLOR:-auto}" = always ] ||
            { [ "${COLOR:-auto}" = auto ] && [ -t 1 ] && [ "${TERM:-}" != dumb ]; }
        }; }
    }
}

command_digest() {
    local raw type digest platforms name repository color='' heading='' reset=''
    local report_indent="${OUTPUT_STATUS_INDENT:-}  " matching_lines line

    if native_color_enabled; then
        color=$'\033[34m'
        heading=$'\033[1;34m'
        reset=$'\033[0m'
    fi

    ask IMAGE "Image name and tag (e.g. php:8.5.13-fpm-trixie)"

    output_status RUN "Inspecting ${IMAGE}"

    if ! raw="$(raw_manifest "$IMAGE")"; then
        error "Could not inspect ${IMAGE}: $(tail -n 1 <<< "$raw")"
        exit 1
    fi

    type="$(media_type "$raw")"
    platforms="$(image_platforms "$raw")"

    if ! digest="$(inspect_image "$IMAGE" --format '{{.Manifest.Digest}}')"; then
        error "Could not resolve index digest for ${IMAGE}: $(tail -n 1 <<< "$digest")"
        exit 1
    fi

    name="${IMAGE%@*}"

    printf '\n'
    printf '%s%sMedia type:%s %s\n' "$report_indent" "$color" "$reset" "$type"
    printf '%s%sDigest:%s     %s\n' "$report_indent" "$color" "$reset" "$digest"
    printf '%s%sPlatforms:%s  %s\n' "$report_indent" "$color" "$reset" "${platforms:-none listed}"
    printf '\n'

    if ! is_index "$type"; then
        warning "WARNING" "This is a single platform manifest, not a multi-platform index."
        warning "WARNING" "Do not use this digest if the image must work on multiple platforms."
        exit 1
    fi

    if [[ "$platforms" != *" "* ]]; then
        warning "WARNING" "This image index contains fewer than two distinct runnable platforms (${platforms:-none})."
        warning "WARNING" "Do not pin this digest for multi-platform builds; wait for upstream to publish the platform images or choose another tag."
        exit 1
    fi

    printf '%s%sPin reference:%s\n\n%s    FROM %s@%s\n' \
        "$report_indent" "$heading" "$reset" "$report_indent" "$name" "$digest"
    if [ "${OUTPUT_COMPACT_TOP_LEVEL:-0}" != 1 ]; then
        printf '\n'
    fi

    repository="${name%%:*}"

    if matching_lines=$(grep -nE "^FROM ${repository}[:@]" "${PINNED_DOCKERFILES[@]}" 2> /dev/null); then
        while IFS= read -r line; do
            printf '%s%s\n' "$report_indent" "$line"
        done <<< "$matching_lines"
        printf '\n'
        OUTPUT_STATUS_INDENT="$report_indent" \
            output_status INFO "Lines above use the same image; update those to the new pin reference"
    fi

    output_outcome OK "Inspected ${IMAGE}; multi-platform pin reference shown above"
}

# Set verify_dockerfile's parity_result for its platform report and summary row.
# Returns: 0 = matching tag, 1 = parity failure, 2 = no explicit tag to compare.
verify_tag_parity() {
    local file=$1 line_number=$2 ref=$3 indent=${4:-'  '} tag_ref pinned_digest tag_digest

    tag_ref="${ref%@*}"
    pinned_digest="${ref##*@}"

    if [[ "${tag_ref##*/}" != *:* ]]; then
        printf '%s%s[WARN]%s Cannot verify tag/digest parity: reference has no explicit tag\n' "$indent" "$YELLOW" "$NC"
        github_annotation warning "$file" "$line_number" "Tag/digest parity not checked" "${ref} has no explicit tag to compare with its digest"
        parity_result='tag/digest parity not checked (no explicit tag)'
        return 2
    fi

    if ! tag_digest="$(inspect_image "$tag_ref" --format '{{.Manifest.Digest}}')"; then
        printf '%s%s[FAIL]%s Could not resolve current tag digest: %s\n' "$indent" "$RED" "$NC" "$(tail -n 1 <<< "$tag_digest")"
        github_annotation error "$file" "$line_number" "Tag digest could not be resolved" "${tag_ref}: $(tail -n 1 <<< "$tag_digest")"
        parity_result='tag digest lookup failed'
        return 1
    fi

    if ! [[ "$tag_digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
        printf '%s%s[FAIL]%s Invalid digest for current tag: %s\n' "$indent" "$RED" "$NC" "$tag_digest"
        github_annotation error "$file" "$line_number" "Invalid tag digest" "${tag_ref} resolved to an invalid digest: ${tag_digest}"
        parity_result='invalid current tag digest'
        return 1
    fi

    if [ "$tag_digest" != "$pinned_digest" ]; then
        printf '%s%s[FAIL]%s Tag digest mismatch: tag resolves to %s, pinned digest is %s\n' "$indent" "$RED" "$NC" "$tag_digest" "$pinned_digest"
        github_annotation error "$file" "$line_number" "Tag and digest do not match" "${tag_ref} resolves to ${tag_digest}, but the Dockerfile pins ${pinned_digest}"
        parity_result="tag digest mismatch (tag: ${tag_digest}; pinned: ${pinned_digest})"
        return 1
    fi

    printf '%s%s[OK]%s Tag digest matches\n' "$indent" "$GREEN" "$NC"
    parity_result='tag digest matches'
}

# Verify external FROM and COPY images, reporting their instruction line numbers.
# Usage: verify_dockerfile <file>
# Returns: 0 = all OK, 1 = problems found, 2 = OK with warnings
verify_dockerfile() {
    local file="$1"
    local line_number ref raw type platforms status=0 warnings=0 first=1
    local parity_result parity_status

    printf '  %s./%s%s\n' "$BOLD" "$file" "$NC"

    if [ ! -f "$file" ]; then
        printf '    %s[FAIL]%s File not found\n\n' "$RED" "$NC"
        github_annotation error "$file" "" "Dockerfile not found" "${file} is listed for base image verification but does not exist"
        IMAGE_ROWS+=("| \`${file}\` | - | - | :x: File not found |")
        return 1
    fi

    while IFS=: read -r line_number ref; do
        if [ "$first" -eq 0 ]; then
            printf '\n'
        fi
        first=0
        printf '    line %s: %s\n' "$line_number" "$ref"

        if ! [[ "$ref" =~ @sha256:[a-f0-9]{64}$ ]]; then
            printf '      %s[WARN]%s Not pinned with digest, uses tag (multi-platform if upstream is)\n' "$YELLOW" "$NC"
            github_annotation warning "$file" "$line_number" "Base image not pinned" "${ref} is not pinned with a digest. Use: make docker-image-digest IMAGE=${ref}"
            IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :warning: Not pinned with digest |")
            warnings=$((warnings + 1))
            continue
        fi

        if [ -z "${MANIFEST_CACHE[$ref]+set}" ]; then
            if ! raw="$(raw_manifest "$ref")"; then
                printf '      %s[FAIL]%s Could not inspect image: %s\n' "$RED" "$NC" "$(tail -n 1 <<< "$raw")"
                github_annotation error "$file" "$line_number" "Base image could not be inspected" "${ref}: $(tail -n 1 <<< "$raw")"
                IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :x: Could not inspect image |")
                status=1
                continue
            fi

            MANIFEST_CACHE[$ref]="$raw"
        fi

        raw="${MANIFEST_CACHE[$ref]}"
        type="$(media_type "$raw")"
        platforms="$(image_platforms "$raw")"

        parity_result=''
        parity_status=0

        verify_tag_parity "$file" "$line_number" "$ref" '      ' || parity_status=$?

        case "$parity_status" in
            0) ;;
            2)
                warnings=$((warnings + 1))
                ;;
            *)
                status=1
                ;;
        esac

        if ! is_index "$type"; then
            printf '      %s[FAIL]%s Single platform digest, replace with index digest (make docker-image-digest)\n' "$RED" "$NC"
            github_annotation error "$file" "$line_number" "Single platform base image digest" "${ref} points to a single platform manifest. Replace it with the multi-platform index digest from: make docker-image-digest IMAGE=${ref%@*}"
            IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :x: Single platform digest; ${parity_result} |")
            status=1
        elif [[ "$platforms" != *" "* ]]; then
            printf '      %s[FAIL]%s Image index contains fewer than two distinct runnable platforms (%s)\n' "$RED" "$NC" "${platforms:-none}"
            github_annotation error "$file" "$line_number" "Insufficient base image platforms" "${ref} contains fewer than two distinct runnable platforms (${platforms:-none}). Wait for upstream platform images or choose another tag and digest."
            IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :x: Fewer than two runnable platforms (${platforms:-none}); ${parity_result} |")
            status=1
        elif [ "$parity_status" -eq 1 ]; then
            printf '      %s[OK]%s Multi-platform: %s\n' "$GREEN" "$NC" "$platforms"
            IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :x: Multi-platform: ${platforms}; ${parity_result} |")
        else
            printf '      %s[OK]%s Multi-platform: %s\n' "$GREEN" "$NC" "$platforms"
            IMAGE_ROWS+=("| \`${file}\` | ${line_number} | \`${ref}\` | :white_check_mark: ${platforms}; ${parity_result} |")
        fi
    done < <(dockerfile_images "$file" locations)

    if ! grep -qiE '^[[:space:]]*FROM([[:space:]]|$)' "$file"; then
        printf '    %s[FAIL]%s No FROM instruction found\n' "$RED" "$NC"
        github_annotation error "$file" "" "No FROM instruction" "${file} does not contain any FROM instruction"
        status=1
    fi

    printf '\n'

    if [ "$status" -eq 0 ] && [ "$warnings" -gt 0 ]; then
        return 2
    fi

    return "$status"
}

doc_link() {
    local path="doc/DOCKER_MULTI_PLATFORM.md"

    if [ -n "${GITHUB_SERVER_URL:-}" ] && [ -n "${GITHUB_REPOSITORY:-}" ] && [ -n "${GITHUB_SHA:-}" ]; then
        printf '[%s](%s/%s/blob/%s/%s)' "$path" "$GITHUB_SERVER_URL" "$GITHUB_REPOSITORY" "$GITHUB_SHA" "$path"
    else
        # shellcheck disable=SC2016 # Literal backticks delimit Markdown code.
        printf '`%s`' "$path"
    fi
}

# Write verification result to GitHub Actions job summary.
# Uses `plain` results of the caller (command_verify).
# Usage: write_verify_summary <failures> <warnings>
write_verify_summary() {
    local failures="$1"
    local warnings="$2"
    local file

    [ -n "${GITHUB_STEP_SUMMARY:-}" ] || return 0

    github_summary "## Docker base image pins" ""

    if [ "$failures" -gt 0 ]; then
        github_summary ":x: **${failures} check(s) failed.** See $(doc_link) how to fix those." ""
    elif [ "$warnings" -gt 0 ]; then
        github_summary ":warning: Base image checks completed with ${warnings} warning(s)." ""
    else
        github_summary ":white_check_mark: All base image pins are valid multi-platform references." ""
    fi

    github_summary "| Multi-platform base images | Result |" "|---|---|"

    for file in "${VERIFY_DOCKERFILES[@]}"; do
        github_summary "| \`${file}\` | ${plain[$file]} |"
    done

    github_summary "" "<details><summary>Base images</summary>" "" "| File | Line | Image | Result |" "|---|---|---|---|"
    github_summary "${IMAGE_ROWS[@]}"
    github_summary "" "</details>"
}

command_verify() {
    local file width=0 failures=0 warnings=0 result
    local -A results=()
    declare -gA MANIFEST_CACHE=()
    declare -ga IMAGE_ROWS=()
    local -A plain=()

    printf '  Verifying external image pins in %s Dockerfiles:\n\n' "${#VERIFY_DOCKERFILES[@]}"

    for file in "${VERIFY_DOCKERFILES[@]}"; do
        [ "${#file}" -gt "$width" ] && width="${#file}"

        result=0
        verify_dockerfile "$file" || result=$?

        case "$result" in
            0)
                results[$file]="${GREEN}OK${NC}"
                plain[$file]=":white_check_mark: OK"
                ;;
            2)
                results[$file]="${YELLOW}OK (with warnings)${NC}"
                plain[$file]=":warning: OK (with warnings)"
                warnings=$((warnings + 1))
                ;;
            *)
                results[$file]="${RED}FAIL${NC}"
                plain[$file]=":x: FAIL"
                failures=$((failures + 1))
                ;;
        esac
    done

    printf '  %sSummary%s\n' "$BOLD" "$NC"
    printf '    Multi-platform base images:\n'

    for file in "${VERIFY_DOCKERFILES[@]}"; do
        printf '      ./%-*s  %s\n' "$width" "$file" "${results[$file]}"
    done

    write_verify_summary "$failures" "$warnings"

    if [ "$failures" -gt 0 ]; then
        if [ "${DOCKER_VERIFY_WRAPPED:-0}" != 1 ]; then
            output_result FAIL "${failures} check(s) failed, see doc/DOCKER_MULTI_PLATFORM.md"
        fi

        exit 1
    fi

    if [ "$warnings" -gt 0 ]; then
        output_result WARN "Base image checks completed with ${warnings} warning(s)"
        return 0
    fi

    if [ "${DOCKER_VERIFY_WRAPPED:-0}" != 1 ]; then
        output_result OK 'All Dockerfiles use valid multi-platform image pins'
    fi
}

# The subshell keeps pipefail local; the guard also works under conditional calls.
inspect_builder_platforms() (
    local color=$1 reset=$2 heading=$3
    local indent="${OUTPUT_STATUS_INDENT:-}  "

    set -o pipefail

    docker buildx inspect --bootstrap |
        awk -v color="$color" -v reset="$reset" -v heading="$heading" -v indent="$indent" '
            /^(Name|Driver|Platforms):/ && !seen[$1]++ {
                if (!printed_heading++) {
                    printf "%s%sBuildx builder%s\n", indent, heading, reset
                    print indent "Current builder and first node"
                    print ""
                }
                colon = index($0, ":")
                label = substr($0, 1, colon)
                value = substr($0, colon + 1)
                sub(/^[[:space:]]+/, "", value)
                printf "%s%s%s%s%*s%s\n", indent, color, label, reset, 12 - length(label), "", value
            }
        ' || exit $?

    printf '\n' &&
        printf '%s%sField descriptions%s\n' "$indent" "$heading" "$reset" &&
        printf '%s\n' \
            "${indent}  Name       Current buildx builder." \
            "${indent}  Driver     Backend used to run the builder." \
            "${indent}  Platforms  Build targets reported for the first builder node."
)

command_platforms() {
    local color='' heading='' reset=''

    if native_color_enabled; then
        color=$'\033[34m'
        heading=$'\033[1;34m'
        reset=$'\033[0m'
    fi

    # Keep an external Bash runner so output_run can relay idle progress.
    export -f inspect_builder_platforms
    output_run 'Inspect buildx builder platforms' bash -c \
        'inspect_builder_platforms "$@"' bash "$color" "$reset" "$heading"
}

command_setup_qemu() {
    ask PLATFORMS "Emulators to install (comma separated, e.g. arm64,amd64 or all)" "arm64,amd64"

    # shellcheck disable=SC2153 # ask assigns PLATFORMS dynamically.
    if ! [[ "$PLATFORMS" =~ ^[a-z0-9,]+$ ]]; then
        error "Invalid emulator list '${PLATFORMS}'"
        exit 64
    fi

    warning "CAUTION" "This runs a privileged container (tonistiigi/binfmt) that registers QEMU emulators on the host."

    if ! confirm "Install QEMU emulators '${PLATFORMS}'?"; then
        output_result SKIP 'QEMU installation cancelled; nothing installed'
        return 0
    fi

    OUTPUT_SUCCESS_MESSAGE='QEMU emulator registration completed' \
        output_run 'Register QEMU emulators' docker run --privileged --rm tonistiigi/binfmt --install "$PLATFORMS"
}

build_args() {
    if [ -n "${TARGET:-}" ]; then
        printf -- '--target\n%s\n' "$TARGET"
    fi

    if grep -qE '^ARG HOST_UID' "$1"; then
        printf -- '--build-arg\nHOST_UID=%s\n--build-arg\nHOST_GID=%s\n' "$(id -u)" "$(id -g)"
    fi
}

ask_dockerfile() {
    ask DOCKERFILE "Dockerfile" "Dockerfile"

    if [ ! -f "$DOCKERFILE" ]; then
        error "Dockerfile '${DOCKERFILE}' not found"
        exit 66
    fi

    local stages final_stage
    stages="$(awk 'toupper($1) == "FROM" && toupper($(NF-1)) == "AS" {print $NF}' "$DOCKERFILE")"
    final_stage="$(awk 'toupper($1) == "FROM" {stage = toupper($(NF-1)) == "AS" ? $NF : ""} END {print stage}' "$DOCKERFILE")"

    if [ -n "$final_stage" ]; then
        ask TARGET "Build target ($(echo "$stages" | paste -sd,))" "$final_stage"
    fi

    if [ -n "${TARGET:-}" ] && ! grep -Fxq -- "$TARGET" <<< "$stages"; then
        error "Build target '${TARGET}' not found in '${DOCKERFILE}'"
        exit 64
    fi
}

command_build() {
    local args=()

    ask PLATFORM "Target platform (e.g. linux/amd64, linux/arm64)" "linux/arm64"

    # shellcheck disable=SC2153 # ask assigns PLATFORM dynamically.
    if [[ "$PLATFORM" == *,* ]]; then
        error "Only one platform is supported, use 'make docker-build-multi-platform' for multiple"
        exit 64
    fi

    validate_platforms "$PLATFORM"
    ask_dockerfile
    ask TAG "Image tag" "symfony-flex-backend:$(printf '%s' "$PLATFORM" | cut -d/ -f2-  | tr '/' '-')"

    mapfile -t args < <(build_args "$DOCKERFILE")

    output_status WARN "Building and loading ${TAG}; an existing local tag may be replaced"

    OUTPUT_SUCCESS_MESSAGE="Built and loaded ${TAG} for ${PLATFORM}; runtime was not verified" \
        output_run "Build and load ${TAG} for ${PLATFORM}" docker buildx build \
        --platform "$PLATFORM" \
        --file "$DOCKERFILE" \
        --tag "$TAG" \
        "${args[@]}" \
        --load \
        "$(dirname "$DOCKERFILE")"
}

command_push() {
    local args=()

    ask PLATFORMS "Target platforms (comma separated)" "linux/amd64,linux/arm64"
    validate_platforms "$PLATFORMS"
    ask_dockerfile
    ask TAG "Image tag including registry (e.g. registry.example.com/symfony-flex-backend:latest)"
    ask BUILDER "buildx builder name" "multi-platform"

    if ! confirm "Build ${DOCKERFILE} for ${PLATFORMS} and push it as ${TAG}?"; then
        output_result SKIP 'Build and push cancelled; nothing built'
        return 0
    fi

    if ! docker buildx inspect "$BUILDER" > /dev/null 2>&1; then
        output_status WARN "Creating buildx builder '${BUILDER}' (docker-container driver)"
        OUTPUT_SUCCESS_MESSAGE="Created buildx builder '${BUILDER}'" \
            output_run "Create buildx builder '${BUILDER}'" docker buildx create --name "$BUILDER" --driver docker-container
    fi

    mapfile -t args < <(build_args "$DOCKERFILE")

    output_status WARN "Building and pushing ${TAG}; the registry tag may be replaced"
    OUTPUT_SUCCESS_MESSAGE="Built and pushed ${TAG} for ${PLATFORMS}; runtime was not verified" \
        output_run "Build and push ${TAG} for ${PLATFORMS}" docker buildx build \
        --builder "$BUILDER" \
        --platform "$PLATFORMS" \
        --file "$DOCKERFILE" \
        --tag "$TAG" \
        "${args[@]}" \
        --push \
        "$(dirname "$DOCKERFILE")"
}

case "${1:-}" in
    check-updates )
        shift
        command_check_updates "$@"
        ;;
    check-php-minor )
        shift
        command_check_php_minor "$@"
        ;;
    update-pins )
        shift
        command_update_pins "$@"
        ;;
    digest )
        require_docker
        command_digest
        ;;
    verify )
        require_docker
        command_verify
        ;;
    platforms )
        require_docker
        command_platforms
        ;;
    setup-qemu )
        require_docker
        command_setup_qemu
        ;;
    build )
        require_docker
        command_build
        ;;
    push )
        require_docker
        command_push
        ;;
    ""|-h|--help|help )
        usage
        ;;
    * )
        error "Unknown command '${1}'"
        printf '\n' >&2
        usage >&2
        exit 64
        ;;
esac
