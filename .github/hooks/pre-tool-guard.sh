#!/usr/bin/env bash

#
# Deny a small set of recognizable destructive Git commands before Bash runs.
#
# Requirements:
#   Bash, the standard `head -c` utility, and jq 1.6 or newer on the agent host.
#
# Details:
#   `head -c` bounds the JSON stream to 16 KiB plus one overflow byte. Only
#   toolName `bash` and object-valued toolArgs.command are inspected. The
#   limited lexer recognizes literal words, simple quotes, environment
#   assignments, `env` and `command` wrappers, supported Git global options,
#   and `;`, `&&`, and `||` chains. Unsupported or ambiguous input returns
#   `{}` with a sanitized diagnostic. No command text is evaluated, executed,
#   logged, or transmitted.
#
# Exit Status:
#   Returns 0 with either `{}` or a documented deny decision. Runtime failures
#   are handled as no-decision results so they do not become implicit denials.
#

set -uo pipefail

readonly MAX_INPUT_BYTES=16384
readonly DENY_OUTPUT='{"permissionDecision":"deny","permissionDecisionReason":"Blocked by the repository pre-tool guard: recognized destructive Git command."}'
readonly NO_DECISION_OUTPUT='{}'

no_decision() {
    printf '%s\n' "$NO_DECISION_OUTPUT"
    printf 'pre-tool guard: %s\n' "$1" >&2
    exit 0
}

if ! command -v jq >/dev/null 2>&1; then
    no_decision 'jq 1.6 or newer is unavailable.'
fi

if ! jq_version=$(jq --version 2>/dev/null); then
    no_decision 'jq version check failed.'
fi

if [[ ! $jq_version =~ ^jq-([0-9]+)\.([0-9]+)(.*)$ ]]; then
    no_decision 'jq version is unsupported.'
fi

jq_major=${BASH_REMATCH[1]}
jq_minor=${BASH_REMATCH[2]}

if (( ${#jq_major} > 3 || ${#jq_minor} > 3 )); then
    no_decision 'jq version is unsupported.'
fi

major=$((10#$jq_major))
minor=$((10#$jq_minor))

if (( major < 1 || (major == 1 && minor < 6) )); then
    no_decision 'jq 1.6 or newer is required.'
fi

if ! command -v head >/dev/null 2>&1; then
    no_decision 'The bounded input reader is unavailable.'
fi

if ! jq_result=$(head -c "$((MAX_INPUT_BYTES + 1))" 2>/dev/null |
    jq -Rsr --argjson max "$MAX_INPUT_BYTES" '
        . as $raw
        | if ($raw | utf8bytelength) > $max then
            "OVERSIZED"
          elif ($raw | contains("\u0000")) then
            "MALFORMED"
          else
            (try ($raw | fromjson) catch null) as $event
            | if ($event | type) != "object" then
                "MALFORMED"
              elif ($event.toolName | type) != "string" then
                "MALFORMED"
              elif $event.toolName != "bash" then
                "UNSUPPORTED_TOOL"
              elif ($event.toolArgs | type) != "object" then
                "MALFORMED"
              elif ($event.toolArgs.command | type) != "string" then
                "MALFORMED"
              elif ($event.toolArgs.command | test("[\\r\\n]")) then
                "MALFORMED"
              elif ($event.toolArgs.command | contains("\u0000")) then
                "MALFORMED"
              else
                "COMMAND\n" + $event.toolArgs.command
              end
          end
    ' 2>/dev/null); then
    no_decision 'The JSON parser or bounded input reader failed.'
fi

case "$jq_result" in
    OVERSIZED)
        no_decision 'Hook input exceeds the supported size limit.'
        ;;
    UNSUPPORTED_TOOL)
        no_decision 'Hook input uses an unsupported tool name.'
        ;;
    MALFORMED)
        no_decision 'Hook input is malformed or missing required fields.'
        ;;
    COMMAND$'\n'*)
        tool_command=${jq_result#*$'\n'}
        ;;
    *)
        no_decision 'The JSON parser returned an unsupported result.'
        ;;
esac

# Tokenize only literal words and the three approved command separators.
# Every other shell metacharacter is ambiguous and prevents a decision.
tokens=()
segment_lengths=()
segment_length=0
current_word=''
word_started=0
command_length=${#tool_command}
position=0
last_separator=''

append_word() {
    if (( word_started )); then
        tokens+=("$current_word")
        segment_length=$((segment_length + 1))
        current_word=''
        word_started=0
    fi
}

while (( position < command_length )); do
    character=${tool_command:position:1}

    case "$character" in
        ' '|$'\t')
            append_word
            position=$((position + 1))
            ;;
        ';')
            append_word

            if (( segment_length == 0 )); then
                no_decision 'Shell syntax is unsupported or ambiguous.'
            fi

            segment_lengths+=("$segment_length")
            segment_length=0
            position=$((position + 1))
            last_separator=';'
            ;;
        '&'|'|')
            append_word
            next_character=${tool_command:position+1:1}

            if [[ $character == '&' && $next_character == '&' ]]; then
                :
            elif [[ $character == '|' && $next_character == '|' ]]; then
                :
            else
                no_decision 'Shell syntax is unsupported or ambiguous.'
            fi

            if (( segment_length == 0 )); then
                no_decision 'Shell syntax is unsupported or ambiguous.'
            fi

            segment_lengths+=("$segment_length")
            segment_length=0
            position=$((position + 2))
            last_separator=$character$next_character
            ;;
        "'"|'"')
            quote=$character
            word_started=1
            position=$((position + 1))
            quote_closed=0

            while (( position < command_length )); do
                character=${tool_command:position:1}

                if [[ $character == "$quote" ]]; then
                    quote_closed=1
                    position=$((position + 1))
                    break
                fi

                if [[ $quote == '"' && (
                    $character == '$' || $character == '`' || $character == $'\\'
                ) ]]; then
                    no_decision 'Shell syntax is unsupported or ambiguous.'
                fi

                current_word+=$character
                position=$((position + 1))
            done

            if (( ! quote_closed )); then
                no_decision 'Shell syntax is unsupported or ambiguous.'
            fi
            ;;
        *)
            if [[ $character =~ ^[[:alnum:]_./:=,+-]$ ]]; then
                current_word+=$character
                word_started=1
                position=$((position + 1))
            else
                no_decision 'Shell syntax is unsupported or ambiguous.'
            fi
            ;;
    esac
done

append_word

if (( segment_length == 0 )) && [[ $last_separator != ';' ]]; then
    no_decision 'Shell syntax is unsupported or ambiguous.'
fi

if (( segment_length > 0 )); then
    segment_lengths+=("$segment_length")
fi

is_assignment() {
    [[ $1 =~ ^[A-Za-z_][A-Za-z0-9_]*=.*$ ]]
}

is_git_global_option() {
    case "$1" in
        --no-pager|--paginate|-p|-P|--exec-path|--no-replace-objects|--no-lazy-fetch|\
        --no-optional-locks|--bare|--literal-pathspecs|--glob-pathspecs|\
        --noglob-pathspecs|--icase-pathspecs)
            return 0
            ;;
        -C|-c|--git-dir|--work-tree|--namespace|--super-prefix|--config-env)
            return 2
            ;;
        -C?*|-c?*|--exec-path=*|--git-dir=*|--work-tree=*|--namespace=*|\
        --super-prefix=*|--config-env=*)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

inspect_segment() {
    local -a words=("$@")
    local count=${#words[@]}
    local index=0
    local option_status
    local option
    local word

    while (( index < count )); do
        word=${words[index]}

        if is_assignment "$word"; then
            index=$((index + 1))
            continue
        fi

        case "$word" in
            env)
                index=$((index + 1))

                if (( index < count )) && [[ ${words[index]} == -- ]]; then
                    index=$((index + 1))
                fi
                ;;
            command)
                index=$((index + 1))

                if (( index < count )) && [[ ${words[index]} == -p ]]; then
                    index=$((index + 1))
                fi

                if (( index < count )) && [[ ${words[index]} == -- ]]; then
                    index=$((index + 1))
                fi
                ;;
            *)
                break
                ;;
        esac
    done

    if (( index >= count )) || [[ ${words[index]} != git ]]; then
        return 1
    fi

    index=$((index + 1))

    while (( index < count )); do
        option=${words[index]}
        is_git_global_option "$option"
        option_status=$?

        if (( option_status == 0 )); then
            index=$((index + 1))
            continue
        fi

        if (( option_status == 2 )); then
            if (( index + 1 >= count )); then
                return 1
            fi

            index=$((index + 2))
            continue
        fi

        break
    done

    if (( index >= count )); then
        return 1
    fi

    case "${words[index]}" in
        reset)
            index=$((index + 1))

            while (( index < count )); do
                if [[ ${words[index]} == -- ]]; then
                    break
                fi

                if [[ ${words[index]} == --hard ]]; then
                    return 0
                fi

                index=$((index + 1))
            done
            ;;
        clean)
            index=$((index + 1))

            while (( index < count )); do
                option=${words[index]}

                if [[ $option == -- ]]; then
                    break
                fi

                # Exclude patterns consume the next word or the rest of -eWORD.
                if [[ $option == --exclude ]]; then
                    index=$((index + 2))
                    continue
                fi

                if [[ $option == --exclude=* || $option == -e?* ]]; then
                    index=$((index + 1))
                    continue
                fi

                if [[ $option == -e ]]; then
                    index=$((index + 2))
                    continue
                fi

                if [[ $option == --force || $option =~ ^-[[:alpha:]]*f[[:alpha:]]*$ ]]; then
                    return 0
                fi

                index=$((index + 1))
            done
            ;;
    esac

    return 1
}

offset=0

for segment_length in "${segment_lengths[@]}"; do
    segment=("${tokens[@]:offset:segment_length}")

    if inspect_segment "${segment[@]}"; then
        printf '%s\n' "$DENY_OUTPUT"
        exit 0
    fi

    offset=$((offset + segment_length))
done

printf '%s\n' "$NO_DECISION_OUTPUT"
