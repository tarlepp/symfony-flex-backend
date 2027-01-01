#!/usr/bin/env bash

#
# Validate workflow YAML, embedded shell, local action metadata, and
# tooling regressions using SHA-pinned validators.
#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#   Direct invocation from the repository root inside the container:
#     bash scripts/checks/lint-workflows.sh
#
# Details:
#   Downloads can use the local validator cache; the zizmor audit runs offline
#   and does not require a GitHub token. Release pins and platform checksums
#   are read from `scripts/checks/workflow-validators.json`.
#
# Callers:
#   Makefile:
#     - `lint-workflows` target.
#   GitHub Actions:
#     - `.github/workflows/main.yml` workflow and local action validation job.
#

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
source scripts/output/command-output.sh

OUTPUT_RUN_GROUPED=1
OUTPUT_STATUS_INDENT='  '

OUTPUT_STATUS_INDENT='' output_status RUN '1/5 - Validate CI gate contracts'

output_run 'CI gate regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/ci-gates-test.py
OUTPUT_STATUS_INDENT='' output_status OK '1/5 - Validate CI gate contracts'

if [[ "$(uname -s)" != Linux ]]; then
    echo "Workflow validation requires Linux; use the PHP development container." >&2
    exit 1
fi

case "$(uname -m)" in
    x86_64)
        arch=amd64
        shellcheck_arch=x86_64
        zizmor_target=x86_64-unknown-linux-gnu
        ;;
    aarch64|arm64)
        arch=arm64
        shellcheck_arch=aarch64
        zizmor_target=aarch64-unknown-linux-gnu
        ;;
    *)
        echo "Unsupported architecture for workflow validation: $(uname -m)" >&2
        exit 1
        ;;
esac

pins=$(python3 scripts/checks/workflow-validator-pins.py scripts/checks/workflow-validators.json)
declare -A tags repositories checksums

while IFS=$'\t' read -r name tag repository _ amd64 arm64; do
    tags["$name"]=$tag
    repositories["$name"]=$repository

    if [[ "$arch" == amd64 ]]; then
        checksums["$name"]=$amd64
    else
        checksums["$name"]=$arm64
    fi
done <<< "$pins"

tools=$(mktemp -d)
trap 'rm -rf "$tools"' EXIT

download() {
    python3 scripts/output/native-output.py --indent \
        python3 scripts/output/native-output.py --indent \
        bash scripts/checks/download-workflow-validator.sh "$1" "$2" "$3" \
        "build/cache/workflow-validators/linux-${arch}/$2"
}

printf '\n' >&2
OUTPUT_STATUS_INDENT='' output_status RUN '2/5 - Prepare pinned workflow validators'

output_run "Prepare and verify actionlint ${tags[ACTIONLINT]}" download \
    "https://github.com/${repositories[ACTIONLINT]}/releases/download/${tags[ACTIONLINT]}/actionlint_${tags[ACTIONLINT]#v}_linux_${arch}.tar.gz" \
    "${checksums[ACTIONLINT]}" "$tools/actionlint.tar.gz"
tar -xzf "$tools/actionlint.tar.gz" -C "$tools" actionlint

output_run "Prepare and verify ShellCheck ${tags[SHELLCHECK]}" download \
    "https://github.com/${repositories[SHELLCHECK]}/releases/download/${tags[SHELLCHECK]}/shellcheck-${tags[SHELLCHECK]}.linux.${shellcheck_arch}.tar.gz" \
    "${checksums[SHELLCHECK]}" "$tools/shellcheck.tar.gz"
tar -xzf "$tools/shellcheck.tar.gz" -C "$tools" --strip-components=1 "shellcheck-${tags[SHELLCHECK]}/shellcheck"

output_run "Prepare and verify action-validator ${tags[VALIDATOR]}" download \
    "https://github.com/${repositories[VALIDATOR]}/releases/download/${tags[VALIDATOR]}/action-validator_linux_${arch}" \
    "${checksums[VALIDATOR]}" "$tools/action-validator"
chmod +x "$tools/action-validator"

output_run "Prepare and verify zizmor ${tags[ZIZMOR]}" download \
    "https://github.com/${repositories[ZIZMOR]}/releases/download/${tags[ZIZMOR]}/zizmor-${zizmor_target}.tar.gz" \
    "${checksums[ZIZMOR]}" "$tools/zizmor.tar.gz"
tar -xzf "$tools/zizmor.tar.gz" -C "$tools" zizmor
OUTPUT_STATUS_INDENT='' output_status OK '2/5 - Prepare pinned workflow validators'

mapfile -d '' workflows < <(
    find .github/workflows -maxdepth 1 -type f \
        \( -name '*.yml' -o -name '*.yaml' \) -print0 | sort -z
)

mapfile -d '' actions < <(
    find .github/actions -type f \
        \( -name action.yml -o -name action.yaml \) -print0 | sort -z
)

if (( ${#workflows[@]} == 0 || ${#actions[@]} == 0 )); then
    echo "Expected workflow files and local action metadata were not found." >&2
    exit 1
fi

authored_workflows=()
agentic_workflows=()

for workflow in "${workflows[@]}"; do
    if [[ "$workflow" == .github/workflows/ai-conflict-proposals.lock.yml ]]; then
        agentic_workflows+=("$workflow")
    else
        authored_workflows+=("$workflow")
    fi
done

printf '\n' >&2
OUTPUT_STATUS_INDENT='' output_status RUN '3/5 - Validate workflows'

output_run "Validate workflow concurrency queues" \
    python3 scripts/checks/check-workflow-concurrency.py "${workflows[@]}"

# actionlint does not yet support GitHub's queue key: rhysd/actionlint#654.
output_run "Workflow syntax and embedded shell (${#authored_workflows[@]} files)" \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/output/native-output.py --indent \
    "$tools/actionlint" -shellcheck "$tools/shellcheck" \
    -ignore '^unexpected key "queue" for "concurrency" section\. expected one of "cancel-in-progress", "group"$' \
    "${authored_workflows[@]}"

# GitHub documents these fields; actionlint v1.7.12 does not recognize them:
# rhysd/actionlint#705 and rhysd/actionlint#762. The paired source and compiler
# hashes are checked by the CI gate suite above. All other diagnostics remain.
if (( ${#agentic_workflows[@]} > 0 )); then
    output_run 'Generated agentic workflow syntax and embedded shell' \
        python3 scripts/output/native-output.py --indent \
        python3 scripts/output/native-output.py --indent \
        "$tools/actionlint" -shellcheck "$tools/shellcheck" \
        -ignore '^unexpected key "queue" for "concurrency" section\. expected one of "cancel-in-progress", "group"$' \
        -ignore '^property "workflow_(repository|sha|ref|file_path)" is not defined in object type \{check_run_id: number; container: \{id: string; network: string\}; services: \{string => \{id: string; network: string; ports: \{string => string\}\}\}; status: string\}$' \
        -ignore '^unexpected key "cache-mode" for "job" section\. expected one of ' \
        "${agentic_workflows[@]}"
fi

# Offline mode skips audits that need the GitHub API, so no token is needed.
output_run 'Workflow and action security audit (zizmor)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/output/native-output.py --indent \
    env RUST_LOG="${RUST_LOG:-warn}" "$tools/zizmor" --no-progress \
    --offline --min-severity low "${workflows[@]}" "${actions[@]}"
OUTPUT_STATUS_INDENT='' output_status OK '3/5 - Validate workflows'

printf '\n' >&2
OUTPUT_STATUS_INDENT='' output_status RUN '4/5 - Validate local actions'

for action in "${actions[@]}"; do
    output_run "Local action metadata: $action" \
        python3 scripts/output/native-output.py --indent \
        python3 scripts/output/native-output.py --indent "$tools/action-validator" "$action"
done

output_run 'Local composite action shell (ShellCheck)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/checks/check-composite-action-shell.py --shellcheck "$tools/shellcheck" "${actions[@]}"

output_run 'Composite action shell regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/checks/tests/composite-action-shell-test.py "$tools/shellcheck"

output_run 'Pre-tool guard regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/checks/tests/pre-tool-guard-test.py

OUTPUT_STATUS_INDENT='' output_status OK '4/5 - Validate local actions'

printf '\n' >&2
OUTPUT_STATUS_INDENT='' output_status RUN '5/5 - Validate tooling scripts'

git ls-files --cached --others --exclude-standard -z -- '*.sh' > "$tools/shell-scripts"
shell_scripts=()

while IFS= read -r -d '' script; do
    if [[ -f "$script" ]]; then
        shell_scripts+=("$script")
    fi
done < "$tools/shell-scripts"

if (( ${#shell_scripts[@]} == 0 )); then
    echo "Expected repository shell scripts were not found." >&2
    exit 1
fi

output_run 'Repository shell scripts (ShellCheck)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/output/native-output.py --indent "$tools/shellcheck" -- \
    "${shell_scripts[@]}"

output_run 'Composer cache mount regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/composer-cache-test.py

output_run 'Analyzer job and gate regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/analyzer-workflow-test.py

output_run 'Core workflow script regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/ci-workflow-steps-test.py

output_run 'Standalone workflow script regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/standalone-workflow-steps-test.py

output_run 'Automatic PR rebase regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/auto-rebase-test.py

output_run 'Mechanical documentation conflict regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/conflict-resolution-policy-test.py

output_run 'AI conflict workflow regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/ai-conflict-proposals-test.py

output_run 'Docker maintenance workflow regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/docker/tests/docker-image-workflow-test.py

output_run 'CVE remediation regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/docker/tests/cve-remediation-test.py

output_run 'Local HTTPS certificate regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/docker/tests/local-certificates-test.py

output_run 'Composer package update regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/checks/tests/composer-updates-test.py

output_run 'Session start hook regressions (offline)' \
    python3 scripts/output/native-output.py --indent \
    python3 scripts/tests/run-workflow-tests.py scripts/checks/tests/session-start-hook-test.py
OUTPUT_STATUS_INDENT='' output_status OK '5/5 - Validate tooling scripts'
