#!/usr/bin/env bash

#
# Validate repository Compose variants and Dev Container JSON.
#
# Usage:
#   From the repository root on the Docker host with the CI PHP service running:
#     make lint-compose
#   Direct invocation from the repository root on the Docker host:
#     bash scripts/ci/ci-validate-compose.sh
#
# Details:
#   Compose configurations are checked on the host; JSON validation uses Python
#   in the CI PHP service.
#
# Callers:
#   Makefile:
#     - `lint-compose` target.
#   GitHub Actions:
#     - `.github/workflows/main.yml` configuration validation job.
#

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."

docker compose config --quiet
docker compose -f compose.yaml -f compose.prod.yaml config --quiet
docker compose -f compose.yaml -f docker/ci-compose.yaml config --quiet
docker compose -f compose.yaml -f .devcontainer/docker-compose.devcontainer.yml config --quiet
docker compose -f compose.yaml -f docker/ci-compose.yaml exec -T php \
    python3 -m json.tool .devcontainer/devcontainer.json /dev/null
