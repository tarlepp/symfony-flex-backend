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

case "${1:-}" in
    check-source)
        if [[ "$(git rev-parse HEAD)" != "$SOURCE_SHA" ]] ||
            [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
            echo '::error::Action maintenance requires the unchanged, clean source checkout.' >&2
            exit 1
        fi
        ;;
    verify)
        reports=build/action-updates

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
                printf '::error::Generated Action pins require compiler regeneration: %s\n' "$path" >&2
                exit 1
            fi

            if [[ ! "$path" =~ ^\.github/workflows/[^/]+\.ya?ml$ &&
                  ! "$path" =~ ^\.github/actions/(.*/)?action\.ya?ml$ ]]; then
                printf '::error::Unexpected Action update path: %s\n' "$path" >&2
                exit 1
            fi

            if [[ "$path" == *','* || "$path" == *$'\n'* || "$path" == *$'\r'* ||
                  "$path" =~ [[:space:]]$ ]]; then
                printf '::error::Action update path cannot be represented in the publication input: %q\n' "$path" >&2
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
        echo 'Usage: action-update-pr.sh {check-source|verify}' >&2
        exit 2
        ;;
esac
