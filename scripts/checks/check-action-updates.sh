#!/bin/bash

#
# Check pinned GitHub Actions and workflow tools for available updates.
#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make check-action-updates
#     make show-action-pins
#     make check-workflow-tool-updates
#     make check-action-updates-strict
#   Direct invocation from the repository root inside the container:
#     ./scripts/checks/check-action-updates.sh
#     ./scripts/checks/check-action-updates.sh --current-pins-md
#     ./scripts/checks/check-action-updates.sh --tools-only
#
# Details:
#   Discovers pins in workflow YAML, local action metadata, and the workflow
#   validator manifest in `scripts/checks/workflow-validators.json`.
#
# Requirements:
#   - Python 3 with PyYAML, git and timeout (for bounded git ls-remote lookups)
#
# Environment:
#   - GIT_BIN
#   - TIMEOUT_BIN
#   - WORKFLOW_DIR
#   - ACTIONS_DIR
#   - TOOL_PINS_FILE
#   - ACTION_UPDATE_PLAN (optional NUL-delimited Action update plan path)
#
# Security Note:
#   Reports available updates and can write a plan, but never edits pins.
#   Review changelogs and test updates before merging.
#
# Callers:
#   Makefile:
#     - `check-action-updates` target, through `action-update-output.sh`.
#     - `show-action-pins` target prints the local Markdown inventory.
#     - `check-workflow-tool-updates` target checks only tool pins with strict outcomes.
#     - `check-action-updates-strict` target preserves failing checker outcomes.
#   GitHub Actions:
#     - `.github/workflows/action-updates.yml` via `scripts/ci/ci-action-update-status.sh`.
#

# Collect discovery and lookup failures so remaining checks still run.
set +e

# shellcheck source=scripts/output/command-output.sh
source "$(dirname "$0")/../output/command-output.sh"

checker_outcome() {
    if [ "${ACTION_OUTPUT_WRAPPED:-0}" != 1 ]; then
        output_result "$@"
    fi
}

# Resolve optional command and inventory path overrides.
GIT_BIN="${GIT_BIN:-git}"
TIMEOUT_BIN="${TIMEOUT_BIN:-timeout}"
WORKFLOW_DIR="${WORKFLOW_DIR:-.github/workflows}"
ACTIONS_DIR="${ACTIONS_DIR:-.github/actions}"
TOOL_PINS_FILE="${TOOL_PINS_FILE:-scripts/checks/workflow-validators.json}"

# Select the requested inventory or update-check mode.
MODE="check"

case "${1:-}" in
    "" ) ;;
    --current-pins-md ) MODE="current-pins-md" ;;
    --tools-only ) MODE="tools-only" ;;
    * )
        printf 'Usage: %s [--current-pins-md|--tools-only]\n' "$0" >&2
        exit 64
        ;;
esac

GREEN=$OUTPUT_GREEN
YELLOW=$OUTPUT_YELLOW
NC=$OUTPUT_RESET

# Discovery state, keyed by owner/repository[/action-path]@version.
declare -A ACTIONS=()
declare -A ACTION_SOURCES=()
declare -A ACTION_REFS=()
declare -A TOOL_KEYS=()

# Check results use the same keys; source locations stay in ACTION_SOURCES.
declare -A ACTION_RESULTS=()
declare -A ACTION_LATEST=()
declare -A ACTION_LATEST_SHAS=()

# Track statistics
TOTAL=0
CURRENT=0
OUTDATED=0
DISCOVERY_WARNINGS=0

discover_actions_in_file() {
    local file=$1 line line_number=0 uses_ref comment_version repo ref version
    local action_key existing_ref source agentic_inventory agentic_line agentic=false
    local -A agentic_lines=()

    if [[ "$file" == *.md ]]; then
        agentic=true
        if ! agentic_inventory=$(python3 "$(dirname "$0")/agentic_workflow.py" "$file"); then
            return 1
        fi

        while IFS= read -r agentic_line; do
            [ -n "$agentic_line" ] || continue
            agentic_lines["$agentic_line"]=1
        done <<< "$agentic_inventory"
    fi

    while IFS= read -r line; do
        line_number=$((line_number + 1))

        if [ "$agentic" = true ] && [ -z "${agentic_lines[$line_number]}" ]; then
            continue
        fi

        [[ "$line" == *uses:* ]] || continue

        uses_ref=$(printf '%s\n' "$line" |
            sed -n 's/.*uses:[[:space:]]*\([^[:space:]#][^[:space:]#]*\).*/\1/p')
        comment_version=$(printf '%s\n' "$line" |
            sed -n 's/.*#[[:space:]]*\([^[:space:]]\+\).*/\1/p')

        [ -n "$uses_ref" ] || continue

        case "$uses_ref" in
            ./*|../*|*/.github/workflows/*) continue ;;
        esac

        repo="${uses_ref%@*}"
        ref="${uses_ref#*@}"

        [[ "$repo" == */* ]] || continue

        source="$file:$line_number"
        version=''

        if [ -n "$comment_version" ]; then
            version="$comment_version"
        elif printf '%s\n' "$ref" | grep -Eq '^v?[0-9]+(\.|$)'; then
            version="$ref"
        fi

        if ! printf '%s\n' "$ref" | grep -Eq '^[0-9a-f]{40}$'; then
            output_status WARN "Unpinned action reference at $source -> $uses_ref"
            DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        fi

        if [ -z "$version" ]; then
            output_status WARN "Cannot determine version for $repo at $source (add '# vX.Y.Z' comment)"
            DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
            continue
        fi

        action_key="$repo@$version"
        existing_ref="${ACTION_REFS[$action_key]}"

        if [ -n "$existing_ref" ] && [ "$existing_ref" != "$ref" ]; then
            output_status WARN "Conflicting pinned refs detected for $action_key: $existing_ref (${ACTION_SOURCES[$action_key]}) vs $ref ($source)"
            DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
            continue
        fi

        ACTIONS["$action_key"]="$version"
        ACTION_REFS["$action_key"]="$ref"

        if [ -n "${ACTION_SOURCES[$action_key]}" ]; then
            ACTION_SOURCES["$action_key"]+=$'\n'"$source"
        else
            ACTION_SOURCES["$action_key"]="$source"
        fi
    done < "$file"
}

discover_action_files() {
    local directory=$1 label=$2 inventory file

    shift 2

    if [ ! -d "$directory" ]; then
        output_status FAIL "$label directory not found: $directory"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    if ! inventory=$(mktemp); then
        output_status FAIL "Cannot create $label discovery inventory"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    if (set -o pipefail; find "$directory" "$@" -print0 | sort -z > "$inventory"); then
        while IFS= read -r -d '' file; do
            if ! discover_actions_in_file "$file"; then
                output_status FAIL "Cannot read action references: $file"
                DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
            fi
        done < "$inventory"
    else
        output_status FAIL "Cannot discover $label files: $directory"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
    fi

    rm -f "$inventory"
}

discover_actions() {
    discover_action_files "$WORKFLOW_DIR" Workflow \
        -maxdepth 1 -type f \( -name '*.yml' -o -name '*.yaml' -o -name '*.md' \) \
        ! -name '*.lock.yml' ! -name '*.lock.yaml'

    discover_action_files "$ACTIONS_DIR" Actions \
        -type f \( -name action.yml -o -name action.yaml \)

    discover_compiler_actions
}

discover_compiler_actions() {
    local inventory repo version ref source key

    if ! inventory=$(python3 "$(dirname "$0")/agentic_workflow.py" --compiler-actions "$WORKFLOW_DIR"); then
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    while IFS=$'\t' read -r repo version ref source; do
        [ -n "$repo" ] || continue
        key="$repo@$version"

        if [ -n "${ACTION_REFS[$key]}" ] && [ "${ACTION_REFS[$key]}" != "$ref" ]; then
            output_status WARN "Conflicting compiler pin for $key: $source"
            DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
            continue
        fi

        ACTIONS["$key"]="$version"
        ACTION_REFS["$key"]="$ref"
        if [ -n "${ACTION_SOURCES[$key]}" ]; then
            ACTION_SOURCES["$key"]+=$'\n'"$source"
        else
            ACTION_SOURCES["$key"]="$source"
        fi
    done <<< "$inventory"
}

print_current_pins_markdown() {
    local action version ref ref_display source

    printf '| Action | Version | Ref | Source |\n'
    printf '|--------|---------|-----|--------|\n'

    while IFS= read -r action; do
        [ -n "$action" ] || continue

        version="${ACTIONS[$action]}"
        ref="${ACTION_REFS[$action]}"
        source="${ACTION_SOURCES[$action]}"

        if [ -n "${TOOL_KEYS[$action]}" ]; then
            ref_display="\`$ref\`"
        elif printf '%s\n' "$ref" | grep -Eq '^[0-9a-f]{40}$'; then
            ref_display="\`${ref:0:8}\`"
        else
            ref_display="\`$ref\`"
        fi

        # shellcheck disable=SC2016 # Literal backticks delimit Markdown code.
        printf '| %s | %s | %s | `%s` |\n' \
            "$action" "$version" "$ref_display" "$source"
    done < <(printf '%s\n' "${!ACTIONS[@]}" | sort)
}

discover_tools() {
    local inventory name version repo ref key

    if ! inventory=$(python3 "$(dirname "$0")/workflow-validator-pins.py" "$TOOL_PINS_FILE"); then
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    while IFS=$'\t' read -r name version repo ref _; do
        key="$repo@$version"

        if [ -n "${ACTION_REFS[$key]}" ] && [ "${ACTION_REFS[$key]}" != "$ref" ]; then
            printf 'Conflicting tool pins for %s\n' "$key" >&2
            DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
            continue
        fi

        ACTIONS["$key"]="$version"
        ACTION_REFS["$key"]="$ref"
        ACTION_SOURCES["$key"]="$TOOL_PINS_FILE:$name"
        TOOL_KEYS["$key"]=1
    done <<< "$inventory"
}

lookup_action_tags() {
    local seconds=$1 context=$2 errors refs status

    shift 2

    if ! errors=$(mktemp); then
        output_status FAIL "$context (cannot create temporary Git diagnostic file)"
        return 1
    fi

    refs=$("$TIMEOUT_BIN" "$seconds" "$GIT_BIN" ls-remote --tags "$@" 2>"$errors")
    status=$?

    if [ "$status" -ne 0 ]; then
        if [ "$status" -eq 124 ]; then
            output_status FAIL "$context (GitHub lookup timed out after ${seconds}s; check network/DNS connectivity and retry)"
        else
            output_status FAIL "$context (git ls-remote failed with exit $status)"
        fi

        if [ -s "$errors" ]; then
            sed 's/^/   Git diagnostic: /' "$errors" >&2
        fi
    fi

    rm -f "$errors"

    [ "$status" -eq 0 ] || return "$status"

    printf '%s\n' "$refs"
}

tag_commit() {
    local tag=$1

    # Annotated tags resolve to their peeled commit; lightweight tags use the ref.
    awk -v ref="refs/tags/$tag" '
        $2 == ref { plain = $1 }
        $2 == ref "^{}" { peeled = $1 }
        END { print peeled ? peeled : plain }
    '
}

check_tool() {
    local key=$1 repo=$2 current=$3 refs latest sha

    TOTAL=$((TOTAL + 1))

    if ! refs=$(lookup_action_tags 20 "Unable to fetch tool tags: $repo" "https://github.com/$repo.git"); then
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    sha=$(tag_commit "$current" <<< "$refs")

    if [ "$sha" != "${ACTION_REFS[$key]}" ]; then
        output_status FAIL "Tool tag/SHA mismatch: $key (${ACTION_SOURCES[$key]}); expected ${ACTION_REFS[$key]}, resolved ${sha:-missing}"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    latest=$(
        printf '%s\n' "$refs" |
            awk '{sub(/^refs\/tags\//, "", $2); print $2}' |
            grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' |
            sort -V |
            tail -n 1
    )

    if [ -z "$latest" ]; then
        output_status FAIL "No stable tool tags found: $repo"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        return
    fi

    if [ "$latest" != "$current" ]; then
        sha=$(tag_commit "$latest" <<< "$refs")

        printf '%s[WARN]%s UPDATE AVAILABLE (tool): %s %s -> %s\n  Commit SHA: %s\n  Source: %s\n  Verify release asset SHA-256 checksums before updating.\n' \
            "$YELLOW" "$NC" "$repo" "$current" "$latest" "$sha" "${ACTION_SOURCES[$key]}"

        OUTDATED=$((OUTDATED + 1))
    else
        printf '%s[OK]%s Tool up-to-date: %s %s @ %s (tag verified)\n' \
            "$GREEN" "$NC" "$repo" "$current" "$sha"

        CURRENT=$((CURRENT + 1))
    fi
}

latest_action_tag() {
    # Sort numeric versions without losing the exact tag needed for SHA lookup.
    awk '{ version = $0; sub(/^v/, "", version); print version "\t" $0 }' |
        LC_ALL=C sort -k1,1V -k2,2 |
        tail -n 1 |
        cut -f2
}

latest_action_version() {
    local action="$1"
    local current_version="$2"
    local tags latest repo_path

    # Extract owner/repo (first two parts) for git ls-remote, handles both:
    # - actions/checkout
    # - github/codeql-action/init
    repo_path=$(printf '%s\n' "$action" | cut -d/ -f1-2)

    if ! tags=$(lookup_action_tags 10 "Unable to fetch action version: $action @ $current_version" --refs "https://github.com/$repo_path.git"); then
        return 1
    fi

    tags=$(
        printf '%s\n' "$tags" |
            awk '{print $2}' |
            sed 's#refs/tags/##'
    )

    # Accept only stable X.Y or X.Y.Z tags, optionally prefixed with v.
    latest=$(
        printf '%s\n' "$tags" |
            grep -E '^v?[0-9]+\.[0-9]+(\.[0-9]+)?$' |
            latest_action_tag
    )

    # Some actions publish only major tags; compare them only for a major pin.
    if [ -z "$latest" ] && [[ "$current_version" =~ ^v?[0-9]+$ ]]; then
        latest=$(
            printf '%s\n' "$tags" |
                grep -E '^v?[0-9]+$' |
                latest_action_tag
        )
    fi

    if [ -z "$latest" ]; then
        output_status FAIL "Unable to fetch action version: $action @ $current_version (GitHub lookup succeeded, but no usable stable version tags were found)"
        return 1
    fi

    printf '%s\n' "$latest"
}

check_action() {
    local key=$1 repo=$2 current=${ACTIONS[$1]} latest refs sha repo_path

    TOTAL=$((TOTAL + 1))

    if ! latest=$(latest_action_version "$repo" "$current"); then
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        ACTION_RESULTS["$key"]='version-error'
        return
    fi

    repo_path=$(printf '%s\n' "$repo" | cut -d/ -f1-2)

    if ! refs=$(lookup_action_tags 10 "Unable to fetch action SHA: $repo @ $latest" \
        "https://github.com/$repo_path.git" "refs/tags/$latest" "refs/tags/$latest^{}"); then
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        ACTION_RESULTS["$key"]=commit-error
        return
    fi

    sha=$(tag_commit "$latest" <<< "$refs")

    if ! printf '%s\n' "$sha" | grep -Eq '^[0-9a-f]{40}$'; then
        output_status FAIL "Unable to fetch action SHA: $repo @ $latest (GitHub lookup succeeded, but the exact tag resolved to a missing or invalid 40-character commit SHA)"
        DISCOVERY_WARNINGS=$((DISCOVERY_WARNINGS + 1))
        ACTION_RESULTS["$key"]=commit-error
        return
    fi

    ACTION_LATEST["$key"]="$latest"
    ACTION_LATEST_SHAS["$key"]="$sha"

    if [ "${latest#v}" != "${current#v}" ] || [ "$sha" != "${ACTION_REFS[$key]}" ]; then
        ACTION_RESULTS["$key"]=update

        OUTDATED=$((OUTDATED + 1))
    else
        ACTION_RESULTS["$key"]=current

        CURRENT=$((CURRENT + 1))
    fi
}

print_action_update() {
    local key=$1 current=${ACTIONS[$1]} latest=${ACTION_LATEST[$1]}
    local sha=${ACTION_LATEST_SHAS[$1]} source prefix='      Source: '

    printf '   %s -> %s\n' "$current" "$latest"

    if [ "${current#v}" = "${latest#v}" ]; then
        printf '      Pin differs from tag commit (same version)\n'
        printf '      Pinned SHA: %s\n' "${ACTION_REFS[$key]}"
    fi

    printf '      SHA:   %s\n' "$sha"
    printf '      Short: %s\n' "${sha:0:8}"

    while IFS= read -r source; do
        [ -n "$source" ] || continue

        printf '%s%s\n' "$prefix" "$source"
        prefix='              '
    done <<< "${ACTION_SOURCES[$key]}"
}

print_repository_results() {
    local repo=$1 key has_update=false all_current=true

    shift

    [ "$#" -gt 0 ] || return

    for key in "$@"; do
        case "${ACTION_RESULTS[$key]}" in
            update)
                has_update=true
                all_current=false
                ;;
            current) ;;
            *)
                all_current=false
                ;;
        esac
    done

    # Lookup failures already have diagnostics; do not label them up-to-date.
    if [ "$has_update" = true ]; then
        printf '%s[WARN]%s UPDATE AVAILABLE: %s\n' "$YELLOW" "$NC" "$repo"

        for key in "$@"; do
            case "${ACTION_RESULTS[$key]}" in
                current)
                    printf '   %s (up-to-date)\n' "${ACTIONS[$key]}"
                    ;;
                version-error)
                    printf '   %s -> (unable to fetch)\n' "${ACTIONS[$key]}"
                    ;;
                commit-error)
                    printf '   %s -> (error fetching SHA)\n' "${ACTIONS[$key]}"
                    ;;
                update)
                    print_action_update "$key"
                    ;;
            esac
        done

        printf '\n'
    elif [ "$all_current" = true ]; then
        printf '%s[OK]%s %s\n' "$GREEN" "$NC" "$repo"

        for key in "$@"; do
            printf '   %s (up-to-date)\n' "${ACTIONS[$key]}"
        done

        printf '\n'
    fi
}

check_repositories() {
    local key repo
    local -A repository_keys=()
    local -a checked_actions=()

    # Newline-separated keys retain each action's version and optional subpath.
    for key in "${!ACTIONS[@]}"; do
        repo="${key%@*}"
        repository_keys["$repo"]+="$key"$'\n'
    done

    while IFS= read -r repo; do
        checked_actions=()

        while IFS= read -r key; do
            [ -n "$key" ] || continue

            if [ -n "${TOOL_KEYS[$key]}" ]; then
                check_tool "$key" "$repo" "${ACTIONS[$key]}"
            else
                check_action "$key" "$repo"

                checked_actions+=("$key")
            fi
        done <<< "${repository_keys[$repo]}"

        print_repository_results "$repo" "${checked_actions[@]}"
    done < <(printf '%s\n' "${!repository_keys[@]}" | sort)
}

print_compiler_updates() {
    local key source found=false

    while IFS= read -r key; do
        [ -n "$key" ] || continue
        [ "${ACTION_RESULTS[$key]}" = update ] || continue

        while IFS= read -r source; do
            [[ "$source" == compiler-owned:* ]] || continue

            if [ "$found" = false ]; then
                printf '%s[INFO]%s Compiler-owned Action updates (advisory only)\n' "$OUTPUT_BLUE" "$NC"
                found=true
            fi

            printf '   %s: %s -> %s (%s)\n' "${key%@*}" "${ACTIONS[$key]}" \
                "${ACTION_LATEST[$key]}" "${source#compiler-owned:}"
        done <<< "${ACTION_SOURCES[$key]}"
    done < <(printf '%s\n' "${!ACTION_RESULTS[@]}" | sort)

    if [ "$found" = true ]; then
        printf '   Review compiler updates separately; these pins are not added to the PR plan.\n\n'
    fi
}

print_summary() {
    output_status INFO 'Action/tool update summary'
    printf 'Actions/tools checked:   %s\n' "$TOTAL"
    printf 'Discovery warnings:      %s%s%s\n' "$YELLOW" "$DISCOVERY_WARNINGS" "$NC"
    printf 'Up-to-date:              %s%s%s\n' "$GREEN" "$CURRENT" "$NC"
    printf 'Updates available:       %s%s%s\n' "$YELLOW" "$OUTDATED" "$NC"
    if [ "$OUTDATED" -gt 0 ] || [ "${ACTION_OUTPUT_WRAPPED:-0}" != 1 ] ||
        [ "${OUTPUT_COMPACT_TOP_LEVEL:-0}" != 1 ]; then
        printf '\n'
    fi

    if [ "$OUTDATED" -gt 0 ]; then
        printf '%sTo update actions:%s\n' "$YELLOW" "$NC"
        printf '1. Review the new versions and their changelogs\n'
        printf '2. Follow the update process in doc/ACTIONS_UPDATE.md\n'
        printf '3. Test changes in a feature branch\n'
        printf '4. Create a PR and verify CI passes\n'
        if [ "$DISCOVERY_WARNINGS" -eq 0 ] || [ "${ACTION_OUTPUT_WRAPPED:-0}" != 1 ] ||
            [ "${OUTPUT_COMPACT_TOP_LEVEL:-0}" != 1 ]; then
            printf '\n'
        fi
    fi
}

finish_checks() {
    if [ "$DISCOVERY_WARNINGS" -gt 0 ]; then
        checker_outcome FAIL 'Discovery or lookup checks failed. Review the failed entries above; resolve pin inconsistencies or retry failed GitHub lookups.'
        return 2
    fi

    if [ "$OUTDATED" -gt 0 ]; then
        checker_outcome WARN "$OUTDATED action/tool update(s) available"
        return 1
    fi

    checker_outcome OK 'All checked actions and tools are up-to-date'
}

write_action_plan() {
    local plan=$1 temporary key source

    if ! temporary=$(mktemp "${plan}.XXXXXX"); then
        output_status FAIL "Cannot create Action update plan: $plan"
        return 2
    fi

    for key in "${!ACTION_RESULTS[@]}"; do
        [ "${ACTION_RESULTS[$key]}" = update ] || continue

        while IFS= read -r source; do
            [ -n "$source" ] || continue
            [[ "$source" != compiler-owned:* ]] || continue

            if ! printf '%s\0%s\0%s\0%s\0%s\0' \
                "${key%@*}" "${ACTIONS[$key]}" "${ACTION_REFS[$key]}" \
                "${ACTION_LATEST[$key]}" "${ACTION_LATEST_SHAS[$key]}" >> "$temporary" ||
                ! printf '%s\0' "$source" >> "$temporary"; then
                rm -f -- "$temporary"
                output_status FAIL "Cannot write Action update plan: $plan"
                return 2
            fi
        done <<< "${ACTION_SOURCES[$key]}"
    done

    if ! mv -- "$temporary" "$plan"; then
        rm -f -- "$temporary"
        output_status FAIL "Cannot publish Action update plan: $plan"
        return 2
    fi
}

main() {
    if [ "$MODE" != "current-pins-md" ] && [ "${ACTION_OUTPUT_WRAPPED:-0}" != 1 ]; then
        output_status RUN 'GitHub Actions and workflow tool updates'
    fi

    if [ "$MODE" != "tools-only" ]; then
        discover_actions
    fi

    discover_tools

    if [ "$DISCOVERY_WARNINGS" -gt 0 ] && [ "$MODE" = "check" ]; then
        output_status WARN "Discovery warnings found: $DISCOVERY_WARNINGS"
        printf '\n'
        output_status INFO 'Continuing with version checks so all findings are shown in this run'
        printf '\n'
    fi

    if [ "${#ACTIONS[@]}" -eq 0 ]; then
        if [ "$DISCOVERY_WARNINGS" -gt 0 ]; then
            checker_outcome FAIL 'Discovery checks failed; no pinned actions or tools could be checked'
            return 2
        fi

        checker_outcome SKIP "No pinned GitHub Actions discovered from $WORKFLOW_DIR or $ACTIONS_DIR"
        return 0
    fi

    if [ "$MODE" = "current-pins-md" ]; then
        print_current_pins_markdown

        [ "$DISCOVERY_WARNINGS" -eq 0 ] || return 2

        return 0
    fi

    printf 'Checking %s GitHub Actions and workflow tools for updates...\n\n' "${#ACTIONS[@]}"

    check_repositories
    print_compiler_updates
    print_summary

    if [ "$DISCOVERY_WARNINGS" -eq 0 ] && [ -n "${ACTION_UPDATE_PLAN:-}" ]; then
        write_action_plan "$ACTION_UPDATE_PLAN" || return 2
    fi

    finish_checks
}

main
exit $?
