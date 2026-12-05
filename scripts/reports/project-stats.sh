#!/bin/bash

#
# Provide the entry point for the read-only project statistics report.
#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make project-stats
#     make project-stats BASE_SHA="$(git rev-parse HEAD^)" HEAD_SHA="$(git rev-parse HEAD)"
#   Direct invocation from the repository root inside the container:
#     bash scripts/reports/project-stats.sh
#     bash scripts/reports/project-stats.sh --base "$(git rev-parse HEAD^)" --head "$(git rev-parse HEAD)"
#
# Details:
#   Delegates collection and formatting to the adjacent Python implementation,
#   preserving its exit status and command-line behavior.
#
# Callers:
#   Makefile:
#     - `project-stats` target.
#   GitHub Actions:
#     - `.github/workflows/main.yml` statistics job invokes the target through
#       `ci-statistics-summary.sh`.
#

set -euo pipefail

exec python3 "$(dirname "${BASH_SOURCE[0]}")/project-stats.py" "$@"
