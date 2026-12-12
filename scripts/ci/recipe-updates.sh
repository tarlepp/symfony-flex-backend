#!/usr/bin/env bash

#
# Verify the checkout and publication boundary for Flex recipe maintenance.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/ci/recipe-updates.sh check-source
#     bash scripts/ci/recipe-updates.sh verify
#     bash scripts/ci/recipe-updates.sh issues
#
# Environment:
#   SOURCE_SHA identifies the triggering commit. verify also reads BASE_BRANCH
#   and writes the stable PR branch to GITHUB_OUTPUT. issues reads SOURCE_SHA,
#   GH_REPO, GH_TOKEN, BASE_BRANCH and UPDATE_RUN_URL.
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
    issues)
        report=build/recipe-updates
        jq -e 'type == "array" and (map(.name) | length == (unique | length)) and all(.[];
            (.name | type == "string" and test("^[a-z0-9_.-]+/[a-z0-9_.-]+$")) and
            (.old_ref | type == "string" and test("^[a-f0-9]{40,64}$")) and
            (.new_ref | type == "string" and test("^[a-f0-9]{40,64}$")) and
            (.files | type == "array" and (length == (unique | length)) and all(.[];
                type == "string" and length > 0 and (test("[[:cntrl:]]") | not))))' \
            "$report/conflicts.json" > /dev/null

        jq -e 'type == "array" and (length == (unique | length)) and all(.[];
            type == "string" and test("^[a-z0-9_.-]+/[a-z0-9_.-]+$"))' \
            "$report/outdated.json" > /dev/null
        jq -e --slurpfile outdated "$report/outdated.json" \
            'all(.[]; .name as $name | ($outdated[0] | index($name)) != null)' \
            "$report/conflicts.json" > /dev/null

        issue_dir=$(mktemp -d)
        trap 'rm -f -- "$issue_dir/issues.json" "$issue_dir/matches.json" "$issue_dir/issue.md" "$issue_dir/payload.json" "$issue_dir/result.json" "$issue_dir/symfony.lock" "$issue_dir/composer.lock" "$issue_dir/current.json"; rmdir -- "$issue_dir"' EXIT
        git show "$SOURCE_SHA:symfony.lock" > "$issue_dir/symfony.lock"
        git show "$SOURCE_SHA:composer.lock" > "$issue_dir/composer.lock"
        jq -e 'type == "object"' "$issue_dir/symfony.lock" > /dev/null
        jq -e 'type == "object" and (.packages | type == "array") and
            (."packages-dev" | type == "array") and
            all((.packages + ."packages-dev")[]; .name | type == "string")' \
            "$issue_dir/composer.lock" > /dev/null
        jq -n --slurpfile symfony "$issue_dir/symfony.lock" \
            --slurpfile composer "$issue_dir/composer.lock" --slurpfile outdated "$report/outdated.json" '
            [($composer[0].packages + $composer[0]."packages-dev")[].name] as $installed |
            [$symfony[0] | to_entries[] |
                select(.key as $name | ($installed | index($name)) != null and
                    ($outdated[0] | index($name)) == null) |
                select(.key | test("^[a-z0-9_.-]+/[a-z0-9_.-]+$")) |
                select(.value.recipe.ref | type == "string" and test("^[a-f0-9]{40,64}$")) |
                .key]' > "$issue_dir/current.json"
        endpoint="repos/$GH_REPO/issues"
        gh api --paginate --slurp "$endpoint?state=open&per_page=100" > "$issue_dir/issues.json"
        jq -e 'type == "array" and all(.[]; type == "array")' "$issue_dir/issues.json" > /dev/null

        while IFS= read -r package; do
            key=$(printf '%s\0%s' "$BASE_BRANCH" "$package" | sha256sum | cut -d ' ' -f1)
            marker="<!-- symfony-recipe-conflict:$key -->"
            jq --arg marker "$marker" \
                '[.[][] | select(has("pull_request") | not) | select((.body // "") | contains($marker))]' \
                "$issue_dir/issues.json" > "$issue_dir/matches.json"
            count=$(jq 'length' "$issue_dir/matches.json")

            if (( count > 1 )); then
                echo "::error::Multiple open conflict issues match $package." >&2
                exit 1
            fi

            {
                printf '%s\n\n' "$marker"
                printf "The Symfony Flex recipe update for \`%s\` has conflicts and needs manual review.\n\n" "$package"
                printf 'Base branch (JSON string): %s\n\n' "$(jq -Rn --arg branch "$BASE_BRANCH" '$branch')"
                printf 'Latest workflow run: %s\n\n' "$UPDATE_RUN_URL"
                printf '**Files requiring manual resolution:**\n\n'
                jq -r --arg package "$package" '
                    .[] | select(.name == $package) | .files |
                    if length == 0 then
                        "No unmerged paths reported; inspect the workflow run."
                    else
                        .[] | "- [ ] Resolve <code>\(. | @html)</code>"
                    end' "$report/conflicts.json"
                printf '\n'
                printf '**Resolution steps:**\n\n'
                printf '1. On the base branch, ensure tracked changes are clean; inspect untracked files for collisions.\n'
                printf '2. Run the recipe update below. Flex may stage partial changes.\n'
                printf '3. Resolve each unmerged file; preserve customizations and remove text conflict markers.\n'
                printf '4. Stage each reviewed resolution, including any deletion, and review all staged and unstaged changes.\n'
                printf '5. Run relevant validation and check that no unmerged paths remain before committing.\n\n'
                printf "\`\`\`bash\nmake recipe-update RECIPE=%s\n\`\`\`\n\n" "$package"
                printf 'This issue is refreshed by automation. Keep review notes in comments.\n'
            } > "$issue_dir/issue.md"
            jq -n --arg title "Resolve Symfony recipe conflict: $package" --rawfile body "$issue_dir/issue.md" \
                '{title: $title, body: $body}' > "$issue_dir/payload.json"

            if (( count == 1 )); then
                number=$(jq -er '.[0].number | select(type == "number" and . > 0 and floor == .)' "$issue_dir/matches.json")
                gh api --method PATCH "$endpoint/$number" --input "$issue_dir/payload.json" > "$issue_dir/result.json"
                printf 'Refreshed conflict issue #%s for %s.\n' "$number" "$package"
            else
                gh api --method POST "$endpoint" --input "$issue_dir/payload.json" > "$issue_dir/result.json"
                printf 'Created conflict issue for %s.\n' "$package"
            fi
        done < <(jq -r '.[].name' "$report/conflicts.json")

        while IFS= read -r package; do
            key=$(printf '%s\0%s' "$BASE_BRANCH" "$package" | sha256sum | cut -d ' ' -f1)
            marker="<!-- symfony-recipe-conflict:$key -->"
            jq --arg marker "$marker" \
                '[.[][] | select(has("pull_request") | not) | select((.body // "") | contains($marker))]' \
                "$issue_dir/issues.json" > "$issue_dir/matches.json"
            count=$(jq 'length' "$issue_dir/matches.json")

            if (( count > 1 )); then
                echo "::error::Multiple open conflict issues match $package." >&2
                exit 1
            fi

            if (( count == 1 )); then
                number=$(jq -er '.[0].number | select(type == "number" and . > 0 and floor == .)' "$issue_dir/matches.json")
                baseline=$(jq -er --arg package "$package" '.[$package].recipe.ref' "$issue_dir/symfony.lock")
                docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T \
                    -e COMPOSER_HOME=/tmp/composer -e COMPOSER=composer.json -e XDEBUG_MODE=off \
                    php python3 scripts/ci/recipe-updates.py --check-current "$package" "$baseline"
                jq -n '{state: "closed", state_reason: "completed"}' > "$issue_dir/payload.json"
                gh api --method PATCH "$endpoint/$number" --input "$issue_dir/payload.json" > "$issue_dir/result.json"
                printf 'Closed resolved conflict issue #%s for %s.\n' "$number" "$package"
            fi
        done < <(jq -r '.[]' "$issue_dir/current.json")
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
        echo 'Usage: recipe-updates.sh {check-source|verify|issues}' >&2
        exit 2
        ;;
esac
