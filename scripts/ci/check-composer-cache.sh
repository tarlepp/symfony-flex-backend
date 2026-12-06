#!/usr/bin/env bash

#
# Verify the Composer cache mount from the CI PHP container.
#
# Usage:
#   From the repository root on the Docker host with the CI PHP service running:
#     GITHUB_WORKFLOW=local-ci make check-composer-cache COMPOSER_CACHE_DIR=/home/dev/.cache/composer
#   From the repository root inside the PHP development container:
#     make check-composer-cache COMPOSER_CACHE_DIR=/home/dev/.cache/composer
#     COMPOSER_CACHE_DIR=/home/dev/.cache/composer bash scripts/ci/check-composer-cache.sh
#
# Details:
#   The path must match Composer's configured cache directory and be writable
#   by the container user; the directory is created when necessary.
#
# Callers:
#   Makefile:
#     - `check-composer-cache` target.
#   GitHub Actions:
#     - `.github/actions/php-bootstrap/action.yml` runs this in the CI PHP service.
#

set -euo pipefail

if [ -z "${COMPOSER_CACHE_DIR:-}" ]; then
    echo "COMPOSER_CACHE_DIR must identify the mounted container cache." >&2
    exit 1
fi

cache=$(composer config cache-dir)

if [ "$cache" != "$COMPOSER_CACHE_DIR" ]; then
    echo "Composer cache directory does not match the mounted container cache." >&2
    exit 1
fi

mkdir -p "$cache"

if [ ! -w "$cache" ]; then
    echo "Composer cache directory is not writable by the container user." >&2
    exit 1
fi

printf 'Composer download cache is mounted and writable: %s\n' "$cache"
