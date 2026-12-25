#!/usr/bin/env bash

#
# Check Docker Compose context before a Make target acts.
#
# Usage:
#   <php|logs|idle> <docker compose command...>.
#
# Details:
#   Read-only checks cover Docker access, Compose availability, and relevant
#   services. The supplied Compose prefix supports local and CI projects.
#   MAKE_CONTEXT_TARGET identifies a Make target in failure diagnostics.
#
# Callers:
#   Makefile:
#     - Host target forwarding checks the PHP service before dispatch.
#     - `bash` uses the `COMPOSE_CONTEXT` helper.
#     - `fish` uses the `COMPOSE_CONTEXT` helper.
#     - `logs` uses the `COMPOSE_CONTEXT` helper.
#     - `start` uses the `COMPOSE_CONTEXT` helper.
#     - `start-build` uses the `COMPOSE_CONTEXT` helper.
#     - `start-prod` uses the `COMPOSE_CONTEXT` helper.
#     - `daemon` uses the `COMPOSE_CONTEXT` helper.
#     - `daemon-build` uses the `COMPOSE_CONTEXT` helper.
#     - `daemon-prod` uses the `COMPOSE_CONTEXT` helper.
#     - `tool-versions-production` checks the production PHP service.
#

set -euo pipefail

# shellcheck source=scripts/output/command-output.sh
source "$(dirname "$0")/../output/command-output.sh"

mode=${1:-}

context_failure() {
    local message=$1

    if [ -n "${MAKE_CONTEXT_TARGET:-}" ]; then
        message+=" (make $MAKE_CONTEXT_TARGET)"
    fi

    output_status FAIL "$message"
}

if [ "$#" -lt 2 ] || [[ ! "$mode" =~ ^(php|logs|idle)$ ]]; then
    context_failure 'Usage: compose-context.sh <php|logs|idle> <docker compose command...>'
    exit 64
fi

shift

if ! command -v docker >/dev/null 2>&1; then
    context_failure 'Docker command is unavailable; run this target on a Docker host'
    exit 127
fi

if ! docker info >/dev/null; then
    context_failure 'Docker daemon is unavailable or inaccessible; check Docker and permissions'
    exit 1
fi

if ! "$@" version >/dev/null; then
    context_failure 'Docker Compose is unavailable; check the Compose plugin'
    exit 1
fi

services=()

case "$mode" in
    php) services=(php) ;;
    logs) services=(php nginx mariadb) ;;
esac

if statuses=$("$@" ps --all --format '{{.Service}}|{{.State}}|{{.Health}}' "${services[@]}"); then
    :
else
    status=$?
    context_failure "Could not inspect Compose services (exit $status)"
    exit "$status"
fi

matching_service_found=false
matching_service_running=false

while IFS='|' read -r service state health; do
    [ -n "$service" ] || continue

    case "$mode" in
        php) [ "$service" = php ] || continue ;;
        logs) [[ "$service" =~ ^(php|nginx|mariadb)$ ]] || continue ;;
    esac

    matching_service_found=true

    if [ "$state" = running ]; then
        matching_service_running=true
    fi

    if [ "$mode" = idle ] && [ "$state" = running ]; then
        context_failure "Compose service '$service' is already running; startup cancelled"
        output_status INFO "To restart this project, run 'make stop' on the Docker host, then rerun your original command"
        output_status INFO "To keep services running and follow application logs instead, run 'make logs' on the Docker host; Ctrl-C only stops following logs"
        exit 1
    fi

    if [ "$mode" = php ] && [ "$state" = running ] && [ -n "$health" ] && [ "$health" != healthy ]; then
        output_status WARN "PHP service health is '$health'; access remains available for troubleshooting"
    fi
done <<< "$statuses"

if [ "$mode" = php ] && [ "$matching_service_running" = false ]; then
    if [ "$matching_service_found" = true ]; then
        context_failure 'PHP Compose service is stopped or not running; inspect Compose logs and start it'
    else
        context_failure 'PHP Compose service is absent; start the development or CI service first'
    fi

    output_status INFO "Run 'make help GROUP=lifecycle' on the Docker host for startup commands; no services were started"
    exit 1
fi

if [ "$mode" = logs ] && [ "$matching_service_found" = false ]; then
    context_failure 'No PHP, nginx or MariaDB containers exist in this Compose project; no logs are available'
    exit 1
fi
