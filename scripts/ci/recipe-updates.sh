#!/usr/bin/env bash

#
# Verify the checkout and publication boundary for Flex recipe maintenance.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/recipe-updates.sh check-source
#     bash scripts/ci/recipe-updates.sh verify
#
# Environment:
#   SOURCE_SHA identifies the triggering commit. verify also reads BASE_BRANCH
#   and writes the stable PR branch to GITHUB_OUTPUT.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/symfony-recipe-updates.yml`.
#

set -euo pipefail

case "${1:-}" in
    check-source)
        current_sha=$(git rev-parse HEAD)

        if [[ "$current_sha" != "$SOURCE_SHA" ]]; then
            echo '::error::The selected branch moved before checkout.' >&2
            exit 1
        fi
        ;;
    verify)
        status=$(git status --porcelain --untracked-files=all)

        if [[ -n "$status" ]]; then
            echo '::error::Recipe checkout has uncommitted or untracked changes.' >&2
            exit 1
        fi

        git diff --name-only --no-renames -z "$SOURCE_SHA" HEAD -- > build/recipe-updates/paths

        while IFS= read -r -d '' path; do
            case "$path" in
                symfony.lock|.env|config/*|src/*|tests/*|migrations/*|public/*|templates/*|translations/*|bin/*) ;;
                *)
                    printf '::error::Recipe update contains a prohibited path: %s\n' "$path" >&2
                    exit 1
                    ;;
            esac

            if [[ -L "$path" || ( -e "$path" && ! -f "$path" ) ]]; then
                printf '::error::Recipe update contains a non-regular file: %s\n' "$path" >&2
                exit 1
            fi

            parent=$(dirname "$path")

            while [[ "$parent" != . ]]; do
                if [[ -L "$parent" ]]; then
                    printf '::error::Recipe update contains a symlinked directory: %s\n' "$parent" >&2
                    exit 1
                fi

                parent=$(dirname "$parent")
            done
        done < build/recipe-updates/paths

        git diff --check "$SOURCE_SHA" HEAD --
        remote_sha=$(git ls-remote --exit-code origin "refs/heads/$BASE_BRANCH" | cut -f1)

        if [[ "$remote_sha" != "$SOURCE_SHA" ]]; then
            echo '::error::The base branch moved during recipe updates.' >&2
            exit 1
        fi

        branch_id=$(printf '%s' "$BASE_BRANCH" | sha256sum | cut -c1-16)
        printf 'branch=chore(deps)/symfony-recipes-%s\n' "$branch_id" >> "$GITHUB_OUTPUT"

        if [[ -s build/recipe-updates/paths ]]; then
            echo 'has_updates=true' >> "$GITHUB_OUTPUT"
        else
            echo 'has_updates=false' >> "$GITHUB_OUTPUT"
        fi
        ;;
    *)
        echo 'Usage: recipe-updates.sh {check-source|verify}' >&2
        exit 2
        ;;
esac
