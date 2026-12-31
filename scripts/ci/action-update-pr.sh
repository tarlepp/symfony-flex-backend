#!/usr/bin/env bash

#
# Verify the checkout and publication boundary for Action update PRs.
#
# Environment:
#   SOURCE_SHA identifies the triggering commit. BASE_BRANCH identifies the
#   selected base; GITHUB_OUTPUT receives the PR branch, update status and
#   verified literal Git pathspecs for publication.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/action-updates.yml`.
#

set -euo pipefail

reports=build/action-updates
compiler_dir="${RUNNER_TEMP:-/tmp}/agentic-compiler"
compiler="$compiler_dir/linux-amd64"
compiler_ref=8320375318b28229673a6b518c5208d774f7f30c
compiler_sha256=706ecc3eb412d19e0fa4059c87bf8e18c945e61d1e599792697e76886a567826

verify_compiler() {
    local actual_sha256
    actual_sha256=$(sha256sum "$compiler")

    if [[ "${actual_sha256%% *}" != "$compiler_sha256" ]] ||
        [[ "$("$compiler" version)" != "gh aw version v1.4.8" ]]; then
        echo '::error::Agentic compiler checksum or version mismatch.' >&2
        exit 1
    fi
}

case "${1:-}" in
    check-source)
        if [[ "$(git rev-parse HEAD)" != "$SOURCE_SHA" ]] ||
            [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
            echo '::error::Action maintenance requires the unchanged, clean source checkout.' >&2
            exit 1
        fi
        ;;
    compiler-baseline)
        rm -f -- "$reports/agentic-compiler-ready" "$reports/agentic-compiled"

        if [[ ! -r "$reports/plan" ]]; then
            echo '::error::Action update plan is missing.' >&2
            exit 1
        fi

        if grep -zEq '^\.github/workflows/[^/]+\.md:[0-9]+$' "$reports/plan"; then
            mkdir -p "$compiler_dir"
            gh release download v1.4.8 --repo github/gh-aw --pattern linux-amd64 \
                --dir "$compiler_dir" --clobber
            chmod +x "$compiler"
            verify_compiler
            "$compiler" compile --gh-aw-ref "$compiler_ref" --no-check-update

            if [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
                echo '::error::Pinned compiler did not reproduce the clean baseline.' >&2
                exit 1
            fi

            touch "$reports/agentic-compiler-ready"
        else
            status=$?
            if [[ "$status" != 1 ]]; then
                echo '::error::Cannot inspect the Action update plan.' >&2
                exit 1
            fi
        fi
        ;;
    compiler-regenerate)
        if [[ -f "$reports/agentic-compiler-ready" ]]; then
            rm -f -- "$reports/agentic-compiled"
            verify_compiler
            "$compiler" compile --gh-aw-ref "$compiler_ref" --no-check-update
            touch "$reports/agentic-compiled"
        fi
        ;;
    verify)

        if [[ "$(git rev-parse HEAD)" != "$SOURCE_SHA" ]] ||
            ! git diff --cached --quiet; then
            echo '::error::Action maintenance changed the source commit or index.' >&2
            exit 1
        fi

        {
            git diff --name-only --no-renames -z --
            git ls-files --others --exclude-standard -z
        } > "$reports/paths"

        while IFS= read -r -d '' path; do
            if [[ "$path" == .github/workflows/*.lock.yml ||
                  "$path" == .github/workflows/*.lock.yaml ]]; then
                if [[ ! -f "$reports/agentic-allowed" ]] ||
                    ! grep -zFxq -- "$path" "$reports/agentic-allowed"; then
                    printf '::error::Generated Action pins require compiler regeneration: %s\n' "$path" >&2
                    exit 1
                fi
            fi

            if [[ ! "$path" =~ ^\.github/workflows/[^/]+\.ya?ml$ &&
                  ! "$path" =~ ^\.github/actions/(.*/)?action\.ya?ml$ ]] &&
                { [[ ! "$path" =~ ^\.github/workflows/[^/]+\.md$ ]] ||
                  [[ ! -f "$reports/agentic-allowed" ]] ||
                  ! grep -zFxq -- "$path" "$reports/agentic-allowed"; }; then
                printf '::error::Unexpected Action update path: %s\n' "$path" >&2
                exit 1
            fi

            if [[ "$path" == *','* || "$path" == *$'\n'* || "$path" == *$'\r'* ||
                  "$path" =~ [[:space:]]$ ]]; then
                printf '::error::Action update path cannot be represented in the publication input: %q\n' "$path" >&2
                exit 1
            fi

            if [[ "$path" != .github/workflows/*.lock.yml &&
                  "$path" != .github/workflows/*.lock.yaml ]] &&
                { [[ ! -f "$reports/prepared-allowed" ]] ||
                  ! grep -zFxq -- "$path" "$reports/prepared-allowed"; }; then
                printf '::error::Action update path is not in the verified plan: %s\n' "$path" >&2
                exit 1
            fi

            if [[ ! -f "$path" || -L "$path" ]] || ! git ls-files --error-unmatch -- ":(literal)$path" > /dev/null; then
                printf '::error::Action update requires a tracked regular file: %s\n' "$path" >&2
                exit 1
            fi

            parent=$(dirname "$path")

            while [[ "$parent" != . ]]; do
                if [[ -L "$parent" ]]; then
                    printf '::error::Symlinked Action update directory: %s\n' "$parent" >&2
                    exit 1
                fi

                parent=$(dirname "$parent")
            done
        done < "$reports/paths"

        git diff --check
        if ! remote_sha=$(git ls-remote --exit-code origin "refs/heads/$BASE_BRANCH" | cut -f1); then
            echo '::error::Cannot verify the remote base branch.' >&2
            exit 1
        fi

        if [[ "$remote_sha" != "$SOURCE_SHA" ]]; then
            echo '::error::The base branch moved during Action discovery.' >&2
            exit 1
        fi

        branch_id=$(printf '%s' "$BASE_BRANCH" | sha256sum | cut -c1-16)
        printf 'branch=chore(deps)/action-updates-%s\n' "$branch_id" >> "$GITHUB_OUTPUT"

        if [[ -s "$reports/paths" ]]; then
            echo 'has_updates=true' >> "$GITHUB_OUTPUT"
            {
                echo 'add_paths<<ACTION_UPDATE_PATHS'

                while IFS= read -r -d '' path; do
                    printf ':(literal)%s\n' "$path"
                done < "$reports/paths"

                echo 'ACTION_UPDATE_PATHS'
            } >> "$GITHUB_OUTPUT"
        else
            echo 'has_updates=false' >> "$GITHUB_OUTPUT"
        fi
        ;;
    *)
        echo 'Usage: action-update-pr.sh {check-source|compiler-baseline|compiler-regenerate|verify}' >&2
        exit 2
        ;;
esac
