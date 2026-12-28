#!/usr/bin/env bash

#
# Report a sanitized, read-only session preflight for this checkout.
#
# Requirements:
#   Bash, jq, GNU-compatible timeout, Git, Docker CLI, and standard coreutils.
#   Docker status is queried only through `/var/run/docker.sock`.
#
# Details:
#   Accepts a camelCase sessionStart JSON object on stdin and reads only `cwd`.
#   Emits one JSON object with sanitized `additionalContext`; child diagnostics
#   and input data are never written to stdout or stderr.
#
# Effects:
#   Reads checkout status, fixed guidance paths, and the named PHP container.
#   Does not start services, change Git state, write repository files, or use
#   network endpoints.
#
# Exit Status:
#   Returns 0 with explicit unavailable or malformed status when checks fail.
#
# Callers:
#   GitHub Copilot hooks:
#     - `.github/hooks/session-start.json` invokes this executable.
#

set -uo pipefail
exec 2>/dev/null

fixed_json_fallback() {
    printf '%s\n' '{"additionalContext":"sessionStart preflight unavailable: jq missing; input, checkout, guidance, and PHP container statuses unknown."}'
}

if ! command -v jq >/dev/null 2>&1; then
    fixed_json_fallback
    exit 0
fi

emit_context() {
    local context=$1
    local output

    if output=$(jq -cn --arg context "$context" '{additionalContext: $context}'); then
        printf '%s\n' "$output"
    else
        printf '%s\n' '{"additionalContext":"sessionStart preflight unavailable: JSON output failed; statuses unknown."}'
    fi
}

for required_utility in timeout head base64 tr env; do
    if ! command -v "$required_utility" >/dev/null 2>&1; then
        emit_context "sessionStart preflight unavailable: missing prerequisite $required_utility; statuses unknown."
        exit 0
    fi
done

LC_ALL=C
export LC_ALL

payload_base64=$(timeout -k 0.1 0.35 head -c 65536 | base64 | tr -d '\n')
payload_status=$?
input_status=valid
cwd=

if (( payload_status != 0 )) || (( ${#payload_base64} > 87380 )); then
    input_status=malformed
else
    cwd_base64=$(
        printf '%s' "$payload_base64" |
            base64 -d |
            jq -er -s '
                if length == 1
                    and (.[0] | type == "object")
                    and (.[0].cwd | type == "string")
                    and (.[0].cwd | length > 0 and length <= 4096)
                    and (.[0].cwd | startswith("/"))
                    and (.[0].cwd | test("[[:cntrl:]]") | not)
                then .[0].cwd | @base64
                else error("invalid sessionStart payload")
                end
            '
    )
    cwd_status=$?

    if (( cwd_status != 0 )); then
        input_status=malformed
    elif ! cwd=$(printf '%s' "$cwd_base64" | base64 -d); then
        input_status=malformed
        cwd=
    fi
fi

script_path=${BASH_SOURCE[0]}
script_directory=${script_path%/*}
if [[ "$script_directory" == "$script_path" ]]; then
    script_directory=.
fi

repository_root=$(cd -- "$script_directory/../.." && pwd -P) || repository_root=
guidance_status=
if [[ -n "$repository_root" ]]; then
    for guidance_path in AGENTS.md CLAUDE.md README.md .github/copilot-instructions.md doc/AI_RULES.md; do
        if [[ -f "$repository_root/$guidance_path" ]]; then
            guidance_value=available
        else
            guidance_value=missing
        fi

        if [[ -n "$guidance_status" ]]; then
            guidance_status+=', '
        fi

        guidance_status+="${guidance_path##*/}=$guidance_value"
    done
else
    guidance_status=unknown
fi

checkout_status=unknown
branch_status=unknown
tracked_status=unknown
untracked_status=unknown
git_note=

if [[ "$input_status" == valid && -n "$repository_root" ]]; then
    if [[ "$cwd" != /* ]] || ! cwd_real=$(cd -- "$cwd" 2>/dev/null && pwd -P); then
        checkout_status=unavailable
        git_note='cwd is invalid'
    elif [[ "$cwd_real" != "$repository_root" && "$cwd_real" != "$repository_root/"* ]]; then
        checkout_status=unavailable
        git_note='cwd is outside this checkout'
    elif ! command -v git >/dev/null 2>&1; then
        checkout_status=unknown
        git_note='missing prerequisite Git'
    else
        git_query() {
            timeout -k 0.1 0.4 env -i \
                PATH="$PATH" \
                HOME=/nonexistent \
                GIT_CONFIG_NOSYSTEM=1 \
                GIT_OPTIONAL_LOCKS=0 \
                GIT_TERMINAL_PROMPT=0 \
                git --no-optional-locks \
                -c core.fsmonitor=false \
                -c core.untrackedCache=false \
                -C "$cwd_real" "$@"
        }

        git_root=$(git_query rev-parse --show-toplevel)
        git_root_status=$?

        if (( git_root_status != 0 )) || [[ "$git_root" != "$repository_root" ]]; then
            checkout_status=unavailable
            git_note='checkout could not be verified'
        else
            checkout_status=verified

            branch=$(git_query symbolic-ref --quiet --short HEAD)
            branch_command_status=$?
            if (( branch_command_status == 0 )); then
                branch=$(jq -rn --arg value "$branch" '$value | gsub("[^ -~]"; "?") | .[0:80]')
                if [[ -n "$branch" ]]; then
                    branch_status=$branch
                else
                    branch_status=unavailable
                    git_note='branch could not be reported'
                fi
            elif (( branch_command_status == 1 )); then
                branch_status=detached
            else
                branch_status=unknown
                git_note='branch query failed or timed out'
            fi

            git_status=$(git_query status --porcelain=v1 --untracked-files=normal)
            git_status_command=$?
            if (( git_status_command == 0 )); then
                tracked_status=no
                untracked_status=no

                while IFS= read -r status_line; do
                    [[ -z "$status_line" ]] && continue
                    [[ "$status_line" == '## '* ]] && continue

                    if [[ "${status_line:0:2}" == '??' ]]; then
                        untracked_status=yes
                    else
                        tracked_status=yes
                    fi
                done <<< "$git_status"
            else
                tracked_status=unknown
                untracked_status=unknown
                git_note='worktree query failed or timed out'
            fi
        fi
    fi
fi

container_status=unknown
container_note=
if ! command -v docker >/dev/null 2>&1; then
    container_note='missing prerequisite Docker'
else
    docker_result=$(
        timeout -k 0.1 0.45 env -i \
            PATH="$PATH" \
            HOME=/nonexistent \
            DOCKER_HOST=unix:///var/run/docker.sock \
            docker --host unix:///var/run/docker.sock \
            ps -a \
            --filter name=symfony-backend-php-fpm \
            --format '{{.Names}}{{"\t"}}{{.State}}'
    )
    docker_status=$?

    if (( docker_status == 0 )); then
        container_status=stopped
        while IFS=$'\t' read -r container_name container_state; do
            if [[ "$container_name" == symfony-backend-php-fpm ]]; then
                if [[ "$container_state" == running ]]; then
                    container_status=running
                else
                    container_status=stopped
                fi
                break
            fi
        done <<< "$docker_result"
    else
        container_note='Docker query failed or timed out'
    fi
fi

if [[ "$input_status" == malformed ]]; then
    checkout_status=unknown
    branch_status=unknown
    tracked_status=unknown
    untracked_status=unknown
    git_note='input is malformed or exceeds the size limit'
fi

context="sessionStart preflight: input=$input_status; checkout=$checkout_status; branch=$branch_status; tracked work=$tracked_status; untracked work=$untracked_status; guidance: $guidance_status; PHP dev container=$container_status."
if [[ -n "$git_note" ]]; then
    context+=" Git: $git_note."
fi
if [[ -n "$container_note" ]]; then
    context+=" Docker: $container_note."
fi

emit_context "$context"
