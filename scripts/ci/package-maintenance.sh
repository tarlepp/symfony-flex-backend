#!/usr/bin/env bash

#
# Run a single Composer-update or CVE-remediation workflow phase.
#
# Usage:
#   From the repository root on the Docker host or GitHub runner:
#     bash scripts/ci/package-maintenance.sh {composer|cve} PHASE
#
# Details:
#   Phases: tools, commit-tools, application, prepare, verify, overview.
#   Composer also supports check-source, install, discover and plan. Container
#   commands use the existing CI PHP service; bootstrap/cleanup remain workflow steps.
#   Discovery writes ignored build/composer-updates/{latest,minor,patch}.json
#   through the existing Make targets. No application hooks or plugins are run.
#   verify checks committed, staged, unstaged and non-ignored untracked paths
#   separately. Renames expose both paths; removed/symlinked inputs are rejected.
#
# Environment:
#   check-source verifies SOURCE_SHA; verify reads SOURCE_SHA/BASE_BRANCH and
#   writes the Composer branch output to GITHUB_OUTPUT. prepare forwards report
#   URLs from the workflow environment; overview reads workflow outcomes/URLs and
#   writes GITHUB_STEP_SUMMARY.
#
# Effects:
#   Update phases modify package files. commit-tools commits on the ephemeral
#   runner only, skipping an unchanged index.
#
# Requirements:
#   Bash, Docker Compose, Git and standard Linux tools. Failures propagate.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/composer-updates.yml`.
#     - `.github/workflows/cve-remediation.yml`.
#

set -euo pipefail

if [[ $# != 2 || ( "$1" != composer && "$1" != cve ) ]]; then
    echo "Usage: $0 {composer|cve} PHASE" >&2
    exit 2
fi

mode=$1
phase=$2
compose=(docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T)
container=("${compose[@]}" -e COMPOSER_HOME=/tmp/composer -e COMPOSER=composer.json)

if [[ "$mode" == composer ]]; then
    reports=build/composer-updates
    updater=scripts/checks/update-composer-packages.py
    tool_message='Chore(deps): update non-major Composer tool packages'
else
    reports=build/cve-remediation
    updater=scripts/docker/cve-remediation.py
    tool_message='Fix(deps): remediate Composer tool vulnerabilities'
fi

case "$phase" in
    check-source)
        if [[ "$mode" != composer ]]; then
            echo '::error::Only Composer maintenance checks the selected checkout.' >&2
            exit 2
        fi

        if [[ "$(git rev-parse HEAD)" != "$SOURCE_SHA" ]]; then
            echo '::error::The selected branch moved before checkout. Run maintenance again.' >&2
            exit 1
        fi
        ;;
    install)
        if [[ "$mode" != composer ]]; then
            echo '::error::Only Composer maintenance installs the dependency checker.' >&2
            exit 2
        fi

        "${container[@]}" php composer \
            --no-interaction --no-plugins --no-scripts install --no-progress --prefer-dist
        ;;
    discover)
        if [[ "$mode" != composer ]]; then
            echo '::error::CVE discovery belongs to its remediation and scanner steps.' >&2
            exit 2
        fi

        mkdir -p "$reports"

        for level in latest minor patch; do
            options='--format=json --locked --timeout=600'

            if [[ "$level" == latest ]]; then
                options+=' --all --ignore-platform-reqs'
            fi

            "${container[@]}" php make "check-dependencies-$level" \
                "DEPENDENCY_OPTIONS=$options" > "$reports/$level.json"
        done
        ;;
    plan)
        if [[ "$mode" != composer ]]; then
            echo '::error::Only Composer maintenance has a separate planning phase.' >&2
            exit 2
        fi

        "${container[@]}" php python3 "$updater" discover
        ;;
    tools|application)
        operation=$phase

        if [[ "$mode" == cve ]]; then
            operation="update-$phase"
        fi

        "${container[@]}" php python3 "$updater" "$operation"
        ;;
    commit-tools)
        git add -- 'tools/*/composer.json' 'tools/*/composer.lock'

        if ! git diff --cached --quiet; then
            git -c user.name='github-actions[bot]' \
                -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
                commit -m "$tool_message" \
                -m 'Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>'
        fi
        ;;
    prepare)
        if [[ "$mode" == composer ]]; then
            "${compose[@]}" -e UPDATE_RUN_URL php python3 "$updater" report
        else
            "${container[@]}" -e SOURCE_RUN_URL -e SOURCE_RUN_KIND -e PREPARATION_RUN_URL \
                php python3 "$updater" prepare
        fi
        ;;
    verify)
        # Separate layers prevent index/worktree reversions from hiding changes.
        {
            git diff --name-only --no-renames -z "$SOURCE_SHA" HEAD --
            git diff --cached --name-only --no-renames -z HEAD --
            git diff --name-only --no-renames -z --
            git ls-files --others --exclude-standard -z
        } > "$reports/changed-paths"

        while IFS= read -r -d '' path; do
            if [[ "$path" != composer.json && "$path" != composer.lock &&
                  ! "$path" =~ ^tools/[^/]+/composer\.(json|lock)$ &&
                  ! ( "$mode" == cve && "$path" == Dockerfile ) ]]; then
                printf '::error::Unexpected package update path: %s\n' "$path" >&2
                exit 1
            fi

            if [[ ! -f "$path" || -L "$path" ]]; then
                printf '::error::Package update must retain a regular file: %s\n' "$path" >&2
                exit 1
            fi

            parent=$(dirname "$path")

            while [[ "$parent" != . ]]; do
                if [[ -L "$parent" ]]; then
                    printf '::error::Symlinked package update directory: %s\n' "$parent" >&2
                    exit 1
                fi

                parent=$(dirname "$parent")
            done
        done < "$reports/changed-paths"

        remote_sha=$(git ls-remote --exit-code origin "refs/heads/$BASE_BRANCH" | cut -f1)

        if [[ "$remote_sha" != "$SOURCE_SHA" ]]; then
            echo '::error::The base branch moved during discovery. Run CI and maintenance again.' >&2
            exit 1
        fi

        if [[ "$mode" == composer ]]; then
            branch_id=$(printf '%s' "$BASE_BRANCH" | sha256sum | cut -c1-16)
            printf 'branch=chore(deps)/composer-updates-%s\n' "$branch_id" >> "$GITHUB_OUTPUT"
        fi
        ;;
    overview)
        if [[ "$mode" == composer ]]; then
            bash "$(dirname "${BASH_SOURCE[0]}")/ci-workflow-overview.sh" \
                'Only same-major updates are proposed. Major upgrades require separate review. Final validation awaits normal PR CI.' \
                'Development container' "$BOOTSTRAP" \
                'Update discovery and planning' "${PLAN:-unavailable}" \
                'Major-upgrade issue reconciliation' "${ISSUES:-unavailable}" \
                'Update report preparation' "${REPORT:-unavailable}" \
                'Composer update pull request' "$PR_OUTCOME" >> "$GITHUB_STEP_SUMMARY"

            {
                printf '\n### Next steps\n\n'
                if [[ "$PR_OUTCOME" == success && -n "$PR_URL" ]]; then
                    printf '* Review the [package update PR](%s), its dependency changes and normal PR CI before merging.\n' "$PR_URL"
                elif [[ "$PR_OUTCOME" == success ]]; then
                    echo '* The PR step returned no PR URL; inspect its output to distinguish no changes from other outcomes.'
                else
                    echo '* No PR publication is confirmed. Inspect failed or skipped steps and rerun after resolving blockers.'
                fi

                if [[ "${ISSUES:-unavailable}" == success ]]; then
                    echo '* Review the major-upgrade tracking issue linked above if one was created or refreshed; no issue is needed when there are no candidates and no existing issue.'
                else
                    echo '* Major-upgrade issue reconciliation did not complete successfully; inspect that step before relying on the inventory.'
                fi
                echo '* For details, inspect the workflow steps and the report artifact if available.'
            } >> "$GITHUB_STEP_SUMMARY"
        else
            {
                printf '## CVE remediation\n\nResult: **%s**\n\n' "$RESULT"
                if [[ -n "$SOURCE_URL" ]]; then
                    printf 'Triggering run: %s\n\n' "$SOURCE_URL"
                else
                    echo 'Triggering run: unavailable.'
                    echo
                fi

                printf '### Next steps\n\n'

                if [[ -n "$PR_URL" ]]; then
                    printf '* Review the [proposed fix](%s), its evidence and final PR CI. Final validation awaits PR CI.\n' "$PR_URL"
                    if [[ "$RESULT" != success ]]; then
                        echo '* This workflow did not complete successfully; inspect its failed steps and evidence before relying on the PR.'
                    fi
                elif [[ "$RESULT" == success && "${PR_OUTCOME:-}" == success ]]; then
                    echo '* The PR action completed without a PR URL; inspect its output to confirm whether any changes were proposed.'
                else
                    echo '* No verified fix was published. Inspect failed or skipped steps and the evidence artifact if available.'
                fi
                echo '* Fresh discovery is not final validation; review application tests and both image scans before merging.'
            } >> "$GITHUB_STEP_SUMMARY"
        fi
        ;;
    *)
        printf '::error::Unknown package maintenance phase: %s\n' "$phase" >&2
        exit 2
        ;;
esac
