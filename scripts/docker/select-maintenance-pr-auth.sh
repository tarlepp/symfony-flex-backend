#!/usr/bin/env bash

#
# Select authentication for a maintenance pull request.
#
# Usage:
#   From the repository root on the GitHub runner:
#     bash scripts/docker/select-maintenance-pr-auth.sh php-minor
#     bash scripts/docker/select-maintenance-pr-auth.sh image-update
#     bash scripts/docker/select-maintenance-pr-auth.sh cve-fix
#     bash scripts/docker/select-maintenance-pr-auth.sh composer-update
#     bash scripts/docker/select-maintenance-pr-auth.sh action-update
#     bash scripts/docker/select-maintenance-pr-auth.sh auto-rebase
#
# Details:
#   Reads APP_CLIENT_ID, APP_PRIVATE_KEY and UPDATE_TOKEN from the environment;
#   credentials are never passed as arguments or written to outputs. Writes the
#   selected method to GITHUB_OUTPUT and any applicable warning to the log or
#   GITHUB_STEP_SUMMARY. PRs require an App or PAT, never GITHUB_TOKEN. Missing
#   credentials skip PHP minor PRs and fail other maintenance updates.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/docker-image-updates.yml`.
#     - `.github/workflows/cve-remediation.yml`.
#     - `.github/workflows/composer-updates.yml`.
#     - `.github/workflows/action-updates.yml`.
#     - `.github/workflows/auto-rebase.yml`.
#     - `.github/workflows/ai-conflict-proposals.lock.yml` uses the auto-rebase mode.
#

set -e

if [ "$#" -ne 1 ] || {
    [ "$1" != php-minor ] && [ "$1" != image-update ] && [ "$1" != cve-fix ] &&
        [ "$1" != composer-update ] && [ "$1" != action-update ] && [ "$1" != auto-rebase ]
}; then
    echo "Usage: $0 {php-minor|image-update|cve-fix|composer-update|action-update|auto-rebase}" >&2
    exit 2
fi

mode=$1

if [ -n "$APP_CLIENT_ID" ] && [ -n "$APP_PRIVATE_KEY" ]; then
    if [ "$mode" = php-minor ]; then
        echo 'method=app' >> "$GITHUB_OUTPUT"
    else
        echo 'app=true' >> "$GITHUB_OUTPUT"
    fi
elif [ -n "$APP_CLIENT_ID" ] || [ -n "$APP_PRIVATE_KEY" ]; then
    if [ "$mode" = php-minor ]; then
        echo 'No PHP migration PR: configure both Docker image update App credentials, or neither.' >> "$GITHUB_STEP_SUMMARY"
    else
        echo '::error::Configure both DOCKER_IMAGE_UPDATE_APP_CLIENT_ID and DOCKER_IMAGE_UPDATE_APP_PRIVATE_KEY, or neither.'
    fi

    exit 1
elif [ -n "$UPDATE_TOKEN" ]; then
    if [ "$mode" = php-minor ]; then
        echo 'method=pat' >> "$GITHUB_OUTPUT"
    else
        echo 'app=false' >> "$GITHUB_OUTPUT"
    fi
elif [ "$mode" = php-minor ]; then
    echo 'No PHP migration PR: configure the Docker image update App or PAT so that the PR triggers CI.' >> "$GITHUB_STEP_SUMMARY"
else
    label='Docker image'
    permissions='Contents, Pull requests and Workflows'

    if [ "$mode" = cve-fix ]; then
        label='CVE remediation'
        permissions='Contents and Pull requests'
    elif [ "$mode" = composer-update ]; then
        label='Composer update'
        permissions='Contents and Pull requests'
    elif [ "$mode" = action-update ]; then
        label='Action update'
    elif [ "$mode" = auto-rebase ]; then
        label='Automatic rebase'
    fi

    message="No $label PR: configure DOCKER_IMAGE_UPDATE_APP_CLIENT_ID and DOCKER_IMAGE_UPDATE_APP_PRIVATE_KEY, or DOCKER_IMAGE_UPDATE_TOKEN. Grant $permissions read/write permissions. GITHUB_TOKEN cannot push workflow changes or trigger PR CI. See doc/GITHUB_WORKFLOWS.md for setup."
    echo "::error::$message"
    echo "$message" >> "$GITHUB_STEP_SUMMARY"
    exit 1
fi
