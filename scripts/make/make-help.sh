#!/usr/bin/env bash

#
# Render registered Make targets and their help metadata.
#
# Usage:
#   From the repository root on the Docker host or in the PHP container:
#     make help
#     make help GROUP=checks
#     make help HELP_COMPACT=1
#   Direct invocation from the repository root:
#     bash scripts/make/make-help.sh checks
#     HELP_COMPACT=1 bash scripts/make/make-help.sh checks
#     bash scripts/make/make-help.sh --targets
#   The --targets mode emits tab-separated completion entries.
#
# Details:
#   Reads registrations and descriptions from Makefiles without invoking Docker.
#
# Callers:
#   Makefile:
#     - `help` target.
#   Scripts:
#     - `scripts/make/make-shell.sh`.
#     - `scripts/make/make-shell.fish`.
#

set -euo pipefail

# shellcheck source=scripts/output/command-output.sh
source "$(dirname "$0")/../output/command-output.sh"

group=${1:-all}
compact=${HELP_COMPACT:-0}
if [ "$#" -gt 0 ]; then
    shift
fi

if [ "$group" != --targets ] && [[ ! "$compact" =~ ^[01]$ ]]; then
    OUTPUT_STATUS_INDENT='  ' output_status FAIL 'HELP_COMPACT must be 0 or 1'
    exit 64
fi

if [[ ! "$group" =~ ^(all|information|tests|quality|checks|reports|setup|lifecycle|docker|--targets)$ ]]; then
    OUTPUT_STATUS_INDENT='  ' output_status FAIL "Unknown help group: $group"
    OUTPUT_STATUS_INDENT='  ' output_status INFO 'Use GROUP=all|information|tests|quality|checks|reports|setup|lifecycle|docker'
    exit 64
fi

makefiles=("$@")
if [ "${#makefiles[@]}" -eq 0 ]; then
    for makefile in Makefile scripts/make/targets/*.mk; do
        if [ -f "$makefile" ]; then
            makefiles+=("$makefile")
        fi
    done
fi

if [ "$group" != --targets ]; then
    printf '  %sAvailable commands%s\n' "$OUTPUT_BLUE" "$OUTPUT_RESET"
    printf '  %sRun from the repository root.%s\n' \
        "$OUTPUT_BLUE" "$OUTPUT_RESET"
    printf '  On the Docker host, non-[HOST] commands are forwarded to the PHP container.\n'
    printf '  Inside the PHP container, non-[HOST] commands run directly.\n'
    printf '  %sFilter:%s make help GROUP=<group> (default: all)\n' "$OUTPUT_BLUE" "$OUTPUT_RESET"
    printf '  %sLayout:%s make help HELP_COMPACT=1 (80-column descriptions)\n' "$OUTPUT_BLUE" "$OUTPUT_RESET"
    if [ "$compact" = 1 ]; then
        printf '  %sGroups:%s lifecycle, setup, information, tests, quality,\n' "$OUTPUT_BLUE" "$OUTPUT_RESET"
        printf '          checks, reports, docker\n'
    else
        printf '  %sGroups:%s lifecycle, setup, information, tests, quality, checks, reports, docker\n' \
            "$OUTPUT_BLUE" "$OUTPUT_RESET"
    fi
    if [ "$group" = all ]; then
        printf '  Routine commands precede overwrite commands; destructive commands appear last.\n'
    else
        printf '  Routine commands first; overwrite and destructive commands last in each group.\n'
    fi
    printf '  %s[HOST]%s marks commands that must run on the Docker host.\n' "$OUTPUT_BLUE" "$OUTPUT_RESET"
    if [ "$compact" = 1 ]; then
        printf '  %s[DESTRUCTIVE]%s deletes/stops resources;\n' "$OUTPUT_RED" "$OUTPUT_RESET"
        printf '  %s[OVERWRITE]%s replaces files or tags.\n\n' "$OUTPUT_YELLOW" "$OUTPUT_RESET"
    else
        printf '  %s[DESTRUCTIVE]%s deletes/stops resources; %s[OVERWRITE]%s replaces files or tags.\n\n' \
            "$OUTPUT_RED" "$OUTPUT_RESET" "$OUTPUT_YELLOW" "$OUTPUT_RESET"
    fi
fi

# REGISTER_TARGET fields are name, group, execution, risk and label. Help uses
# name, group, execution, risk and registration order, then joins the recipe
# descriptions.
awk -v red="$OUTPUT_RED" -v reset="$OUTPUT_RESET" -v indent='  ' '
    /^\$\(call REGISTER_TARGET,/ {
        record = $0
        sub(/^\$\(call REGISTER_TARGET,/, "", record)
        sub(/\)$/, "", record)
        split(record, fields, ",")
        name = fields[1]

        if (name in groups) {
            print indent red "[FAIL]" reset " Duplicate target metadata: " name > "/dev/stderr"
            invalid = 1
        }

        groups[name] = fields[2]
        executions[name] = fields[3]
        risks[name] = fields[4]
        registration_order[name] = ++registrations
    }
    /^[a-zA-Z0-9-]+:.*## / {
        name = $0
        sub(/:.*/, "", name)

        description = $0
        sub(/^.*## /, "", description)
        descriptions[name] = description
    }
    END {
        for (name in descriptions) {
            if (!(name in groups) || groups[name] == "hidden") {
                print indent red "[FAIL]" reset " Missing help metadata: " name > "/dev/stderr"
                invalid = 1
            }
        }

        for (name in groups) {
            if (groups[name] != "hidden" && !(name in descriptions)) {
                print indent red "[FAIL]" reset " Missing target description: " name > "/dev/stderr"
                invalid = 1
            }
        }

        if (invalid) {
            exit 1
        }

        for (name in descriptions) {
            print name "\t" descriptions[name] "\t" groups[name] "\t" risks[name] "\t" registration_order[name] "\t" executions[name]
        }
    }
' "${makefiles[@]}" | LC_ALL=C sort -t $'\t' -k1,1 | awk -F '\t' \
    -v blue="$OUTPUT_BLUE" -v green="$OUTPUT_GREEN" \
    -v yellow="$OUTPUT_YELLOW" -v red="$OUTPUT_RED" -v reset="$OUTPUT_RESET" \
    -v indent='  ' -v selected="$group" -v compact="$compact" '
    function print_entry(group, risk, entry_index, section, host_marker, host_text, column, padding, width, words, count, line, i) {
        host_text = entry_executions[group, risk, entry_index] == "host" ? "[HOST] " : ""
        host_marker = host_text == "" ? "" : blue "[HOST]" reset " "
        section = selected == "all" && risk == 2 ? 0 : group
        column = compact == 1 ? 6 : 5 + max_name_width + section_marker_width[section]
        padding = section_marker_width[section] - length(entry_markers[group, risk, entry_index]) - length(host_text)
        width = (compact == 1 ? 80 : 100) - column
        count = split(entry_descriptions[group, risk, entry_index], words, / +/)
        line = ""
        if (compact == 1) {
            printf "    %s%s%s", green, entry_names[group, risk, entry_index], reset
            if (entry_markers[group, risk, entry_index] != "") {
                printf " %s[%s]%s", entry_marker_colors[group, risk, entry_index],
                    risk == 2 ? "DESTRUCTIVE" : "OVERWRITE", reset
            }
            if (host_text != "") {
                printf " %s[HOST]%s", blue, reset
            }
            printf "\n%*s", column, ""
        } else {
            printf "    %s%-*s%s %s%s%s%s",
                green, max_name_width, entry_names[group, risk, entry_index],
                reset, entry_marker_colors[group, risk, entry_index],
                entry_markers[group, risk, entry_index], reset, host_marker
            printf "%*s", padding, ""
        }
        for (i = 1; i <= count; i++) {
            if (line != "" && length(line) + 1 + length(words[i]) > width) {
                printf "%s\n%*s", line, column, ""
                line = ""
            }
            line = line == "" ? words[i] : line " " words[i]
        }
        printf "%s\n", line
    }
    BEGIN {
        # Group IDs index titles and entries; order maps display positions to IDs.
        groups["lifecycle"] = 1
        groups["docker"] = 2
        groups["setup"] = 3
        groups["tests"] = 4
        groups["checks"] = 5
        groups["quality"] = 6
        groups["information"] = 7
        groups["reports"] = 8

        order[1] = 1
        order[2] = 3
        order[3] = 7
        order[4] = 4
        order[5] = 6
        order[6] = 5
        order[7] = 8
        order[8] = 2
    }
    {
        # Input columns: target, description, group, risk, registration order, execution.
        if (!($3 in groups) || ($4 != "" && $4 != "DESTRUCTIVE" && $4 != "OVERWRITE")) {
            print indent red "[FAIL]" reset " Invalid help metadata: " $1 > "/dev/stderr"
            invalid = 1
            next
        }

        group = groups[$3]
        group_names[group] = $3
        if (selected == "--targets") {
            marker = $4 == "" ? "" : "[" $4 "] "
            host_marker = $6 == "host" ? "[HOST] " : ""
            records = records $1 "\t" marker host_marker $2 "\n"
            next
        }

        if (selected != "all" && selected != $3) {
            next
        }

        risk = $4 == "DESTRUCTIVE" ? 2 : ($4 == "OVERWRITE" ? 1 : 0)
        marker = $4 == "" ? "" : "[" $4 "] "
        marker_color = risk == 2 ? red : yellow
        entry_index = $5
        entry_names[group, risk, entry_index] = $1
        entry_markers[group, risk, entry_index] = marker
        entry_marker_colors[group, risk, entry_index] = marker_color
        entry_descriptions[group, risk, entry_index] = $2
        entry_executions[group, risk, entry_index] = $6
        section = selected == "all" && risk == 2 ? 0 : group
        marker_width = length(marker) + ($6 == "host" ? length("[HOST] ") : 0)
        if (marker_width > section_marker_width[section]) {
            section_marker_width[section] = marker_width
        }
        if (length($1) > max_name_width) {
            max_name_width = length($1)
        }
        if (entry_index > max_entry_index) {
            max_entry_index = entry_index
        }
        if (selected == "all" && risk == 2) {
            destructive_populated = 1
        } else {
            populated[group] = 1
        }
    }
    END {
        if (invalid) {
            exit 1
        }

        if (selected == "--targets") {
            printf "%s", records
            exit
        }

        titles[1] = "Docker lifecycle and interactive sessions"
        titles[2] = "Docker images and host maintenance"
        titles[3] = "Setup, dependencies and application maintenance"
        titles[4] = "Application tests and tooling regressions"
        titles[5] = "Dependency, security and license checks"
        titles[6] = "Linting and static analysis"
        titles[7] = "Configuration and information"
        titles[8] = "Reports and uploads"

        first = 1
        for (i = 1; i <= 8; i++) {
            group = order[i]
            if (populated[group]) {
                if (!first) {
                    printf "\n"
                }
                first = 0
                printf "  %s%s [GROUP=%s]%s\n", blue, titles[group], group_names[group], reset
                for (risk = 0; risk <= (selected == "all" ? 1 : 2); risk++) {
                    for (entry_index = 1; entry_index <= max_entry_index; entry_index++) {
                        if ((group, risk, entry_index) in entry_names) {
                            print_entry(group, risk, entry_index)
                        }
                    }
                }

            }
        }
        if (destructive_populated) {
            if (!first) {
                printf "\n"
            }
            first = 0
            printf "  %sDestructive commands%s\n", red, reset
            for (i = 1; i <= 8; i++) {
                group = order[i]
                for (entry_index = 1; entry_index <= max_entry_index; entry_index++) {
                    if ((group, 2, entry_index) in entry_names) {
                        print_entry(group, 2, entry_index)
                    }
                }
            }
        }
        if (!first && ENVIRON["OUTPUT_COMPACT_TOP_LEVEL"] != "1") {
            printf "\n"
        }
    }
'
