#!/usr/bin/env python3
"""Test workflow lint output, failure propagation, and validator caching offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make test-command-output
#     make test-workflow-output
#   To run only this suite from the repository root inside the container:
#     python3 scripts/checks/tests/lint-workflows-output-test.py
#
# Requirements:
#   Python 3, PyYAML, Bash, and standard Linux command-line tools. The suite
#   substitutes fixtures for downloads and validator binaries.
#
# Details:
#   Each test runs in a temporary copy of the relevant repository files.
#   Repeated runs within a test share that fixture's cache so cold and warm
#   behavior can be compared without touching the repository cache. Metadata-only
#   release scenarios use real archives and SHA-256 verification; only upstream
#   lookups, downloads and validator executables are replaced with fixtures.
#
# Callers:
#   Scripts:
#     - `scripts/tests/command-output-contract-test.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.
#   Makefile:
#     - `test-workflow-output` target.
#     - `test-command-output` runs the aggregate suite.

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
FIXTURE_TAGS = {
    "ACTIONLINT": "v1.2.3",
    "SHELLCHECK": "v2.3.4",
    "VALIDATOR": "v3.4.5",
    "ZIZMOR": "v4.5.6",
}


class WorkflowOutputTest(unittest.TestCase):
    def setUp(self):
        """Build a throwaway checkout around the real validator entrypoint."""
        self.temporary = tempfile.TemporaryDirectory(prefix="workflow-output-")

        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

        for directory in (
            "scripts/checks/tests",
            "scripts/ci/tests",
            "scripts/docker/tests",
            "scripts/output",
            "scripts/tests",
            "bin",
            ".github/workflows",
            ".github/actions/example",
        ):
            (self.root / directory).mkdir(parents=True)

        for name in (
            "checks/lint-workflows.sh",
            "checks/agentic_workflow.py",
            "checks/check-workflow-concurrency.py",
            "checks/check-composite-action-shell.py",
            "checks/download-workflow-validator.sh",
            "checks/workflow-validator-pins.py",
            "ci/ci-prerequisite-gate.sh",
            "ci/ci-result-gate.sh",
            "ci/ci-gate-common.sh",
            "ci/ci-block-draft.sh",
            "ci/ci-workflow-overview.sh",
            "ci/ci-docker-hub-auth.sh",
            "ci/ci-action-update-status.sh",
            "ci/action-update-pr.sh",
            "ci/ci-run-analyzer.sh",
            "ci/ci-statistics-summary.sh",
            "ci/ci-job-overview.sh",
            "ci/standalone-workflow-steps.sh",
            "docker/image-update-overview.sh",
            "output/command-output.sh",
            "output/native-output.py",
            "tests/run-workflow-tests.py",
        ):
            shutil.copyfile(ROOT / "scripts" / name, self.root / "scripts" / name)

        self.pins_file = self.root / "scripts/checks/workflow-validators.json"
        pins = json.loads((ROOT / "scripts/checks/workflow-validators.json").read_text())

        for index, (tool, tag) in enumerate(FIXTURE_TAGS.items(), start=1):
            pins[tool]["tag"] = tag
            pins[tool]["commit"] = f"{index:040x}"
            pins[tool]["sha256"] = {
                "amd64": f"{index:064x}",
                "arm64": f"{index + len(FIXTURE_TAGS):064x}",
            }

        self.pins_file.write_text(json.dumps(pins))

        shutil.copyfile(
            ROOT / "scripts/ci/tests/ci-gates-test.py",
            self.root / "scripts/ci/tests/ci-gates-test.py",
        )

        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            shutil.copyfile(workflow, self.root / ".github/workflows" / workflow.name)

        for workflow in (ROOT / ".github/workflows").glob("*.md"):
            shutil.copyfile(workflow, self.root / ".github/workflows" / workflow.name)

        # Stand-ins let each nested suite fail without running unrelated tests.
        for path, variable in (
            ("scripts/ci/tests/composer-cache-test.py", "CACHE_TEST_EXIT"),
            ("scripts/ci/tests/analyzer-workflow-test.py", "ANALYZER_TEST_EXIT"),
            ("scripts/ci/tests/ci-workflow-steps-test.py", "CORE_WORKFLOW_TEST_EXIT"),
            ("scripts/ci/tests/standalone-workflow-steps-test.py", "STANDALONE_WORKFLOW_TEST_EXIT"),
            ("scripts/ci/tests/auto-rebase-test.py", "AUTO_REBASE_TEST_EXIT"),
            ("scripts/ci/tests/conflict-resolution-policy-test.py", "CONFLICT_POLICY_TEST_EXIT"),
            ("scripts/ci/tests/ai-conflict-proposals-test.py", "AI_CONFLICT_TEST_EXIT"),
            ("scripts/docker/tests/docker-image-workflow-test.py", "DOCKER_WORKFLOW_TEST_EXIT"),
            ("scripts/docker/tests/cve-remediation-test.py", "CVE_TEST_EXIT"),
            ("scripts/docker/tests/local-certificates-test.py", "CERTIFICATE_TEST_EXIT"),
            ("scripts/checks/tests/composer-updates-test.py", "COMPOSER_UPDATE_TEST_EXIT"),
            ("scripts/checks/tests/session-start-hook-test.py", "SESSION_START_TEST_EXIT"),
            ("scripts/checks/tests/composite-action-shell-test.py", "COMPOSITE_TEST_EXIT"),
            ("scripts/checks/tests/pre-tool-guard-test.py", "PRE_TOOL_GUARD_TEST_EXIT"),
        ):
            (self.root / path).write_text(
                "import os\nimport sys\nimport unittest\n"
                f"status = int(os.environ.get('{variable}', '0'))\n"
                "if status: sys.exit(status)\n"
                "sys.argv = sys.argv[:1]\n"
                "class Example(unittest.TestCase):\n"
                "    def test_example(self): pass\n"
            )

        (self.root / ".github/actions/example/action.yml").write_text(
            "name: fixture\nruns:\n  using: composite\n  steps:\n"
            "    - name: Fixture shell\n      shell: bash\n      run: echo fixture\n"
        )

        fixture = """#!/usr/bin/env bash
name=$(basename "$0")
printf '%s %s\\n' "$name" "$*" >> "$CALLS"
if [ "$name" = "${FAIL_TOOL:-}" ]; then
    printf 'fixture failure: %s\\n' "$name" >&2
    exit 7
fi
case "$name" in
    curl)
        while [ "$1" != --output ]; do shift; done
        if [ "${CURL_TIMEOUT:-}" = 1 ]; then
            printf 'partial download' > "$2"
            printf 'curl: (28) fixture transfer timed out\\n' >&2
            exit 28
        fi
        cp "$FIXTURE" "$2"
        ;;
    tar)
        while [ "$1" != -C ]; do shift; done
        directory=$2
        shift 2
        name=$(basename "${!#}")
        cp "$FIXTURE" "$directory/$name"
        chmod +x "$directory/$name"
        ;;
    sha256sum)
        read -r checksum file
        if ! cmp -s "$file" "$FIXTURE"; then
            printf 'fixture checksum mismatch\\n' >&2
            exit 9
        fi
        ;;
    uname)
        if [ "$1" = -m ]; then printf '%s\\n' "${FIXTURE_ARCH:-x86_64}"; else echo Linux; fi
        ;;
    shellcheck)
        if [ "${1:-}" = --shell ]; then cat >> "$CALLS"; fi
        for input in "$@"; do
            if [ "$input" = "${FAIL_SHELLCHECK_SCRIPT:-}" ]; then
                printf 'fixture shell finding: %s\\n' "$input" >&2
                exit 7
            fi
        done
        ;;
    zizmor)
        printf 'RUST_LOG=%s\\n' "$RUST_LOG" >> "$CALLS"
        printf 'WARN: fixture warning remains visible\\n' >&2
        printf 'No findings to report. (1 ignored, 15 suppressed)\\n'
        ;;
esac
"""
        self.fixture = self.root / "fixture"

        self.fixture.write_text(fixture)
        self.fixture.chmod(0o755)

        for name in ("curl", "tar", "sha256sum", "uname"):
            shutil.copyfile(self.fixture, self.root / "bin" / name)
            (self.root / "bin" / name).chmod(0o755)

        subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)

    def run_script(self, **overrides):
        """Return the process result and tool calls for this run, keeping the cache."""
        real_gate_suite = overrides.pop("REAL_GATE_SUITE", "") == "1"
        preserve_gate_suite = overrides.pop("PRESERVE_GATE_SUITE", "") == "1"
        gate_suite = self.root / "scripts/ci/tests/ci-gates-test.py"

        # Avoid rerunning the expensive nested suite unless its integration is under test.
        if not real_gate_suite and not preserve_gate_suite:
            gate_suite.write_text(
                "import unittest\n"
                "class Example(unittest.TestCase):\n"
                "    def test_gate_fixture(self): pass\n",
            )

        (self.root / "calls").unlink(missing_ok=True)
        environment = dict(
            os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
            CALLS=str(self.root / "calls"), FIXTURE=str(self.fixture),
            COLOR="never", NO_COLOR="", FAIL_TOOL="",
        )

        environment.pop("RUST_LOG", None)
        environment.update(overrides)

        result = subprocess.run(
            ["bash", "scripts/checks/lint-workflows.sh"], cwd=self.root, env=environment,
            text=True, capture_output=True, check=False,
        )

        calls = self.root / "calls"

        return result, calls.read_text() if calls.exists() else ""

    def test_invalid_queue_fails_workflow_validation(self):
        workflow = self.root / ".github/workflows/composer-updates.yml"
        workflow.write_text(workflow.read_text().replace("  queue: max\n", "  queue: invalid\n"))

        result, calls = self.run_script()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid concurrency queue", result.stderr)
        self.assertNotIn("actionlint -shellcheck", calls)

    def test_queue_validation_handles_workflow_and_job_declarations(self):
        workflow = self.root / "fixture.yml"
        cases = (
            ("concurrency: group\n", True),
            ("concurrency:\n  group: a\n  queue: single\n", True),
            ("concurrency:\n  group: a\n  queue: max\n", True),
            ("jobs:\n  test:\n    concurrency:\n      group: a\n      queue: max\n"
             "      cancel-in-progress: false\n", True),
            ("concurrency:\n  group: a\n  queue: invalid\n", False),
            ("jobs:\n  test:\n    concurrency:\n      group: a\n      queue: true\n", False),
            ("jobs:\n  test:\n    concurrency:\n      group: a\n      queue: invalid\n", False),
            ("concurrency:\n  group: a\n  queue: max\n  cancel-in-progress: true\n", False),
            ("concurrency:\n  group: a\n  queue: max\n  cancel-in-progress: ${{ true }}\n", False),
            ("concurrency:\n  group: a\n  queue: max\n  queue: single\n", False),
            ("concurrency: a\nconcurrency:\n  group: b\n  queue: invalid\n", False),
            ("concurrency: [\n", False),
        )

        for contents, valid in cases:
            with self.subTest(contents=contents):
                workflow.write_text(contents)
                result = subprocess.run(
                    ["python3", "scripts/checks/check-workflow-concurrency.py", str(workflow)],
                    cwd=self.root, text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode == 0, valid, result.stderr)

    def test_named_stages_keep_warnings_and_native_audit_summary(self):
        result, calls = self.run_script(REAL_GATE_SUITE="1")

        self.assertEqual(result.returncode, 0, result.stderr)

        for label in (
            "CI gate regressions (offline)",
            "Validate workflow concurrency queues",
            f"Prepare and verify actionlint {FIXTURE_TAGS['ACTIONLINT']}",
            f"Prepare and verify ShellCheck {FIXTURE_TAGS['SHELLCHECK']}",
            f"Prepare and verify action-validator {FIXTURE_TAGS['VALIDATOR']}",
            f"Prepare and verify zizmor {FIXTURE_TAGS['ZIZMOR']}",
            "Workflow syntax and embedded shell (12 files)",
            "Generated agentic workflow syntax and embedded shell",
            "Workflow and action security audit (zizmor)",
            "Local action metadata: .github/actions/example/action.yml",
            "Local composite action shell (ShellCheck)",
            "Composite action shell regressions (offline)",
            "Pre-tool guard regressions (offline)",
            "Repository shell scripts (ShellCheck)",
            "Composer cache mount regressions (offline)",
            "Analyzer job and gate regressions (offline)",
            "Core workflow script regressions (offline)",
            "Standalone workflow script regressions (offline)",
            "Automatic PR rebase regressions (offline)",
            "Mechanical documentation conflict regressions (offline)",
            "AI conflict workflow regressions (offline)",
            "Docker maintenance workflow regressions (offline)",
            "CVE remediation regressions (offline)",
            "Composer package update regressions (offline)",
            "Session start hook regressions (offline)",
        ):
            self.assertIn("[RUN] " + label, result.stderr)
            self.assertIn("[OK] " + label, result.stderr)

        self.assertIn("fixture warning remains visible", result.stderr)
        self.assertIn("1 ignored, 15 suppressed", result.stdout)
        self.assertEqual(calls.count("sha256sum --check --quiet"), 4)
        self.assertIn("zizmor --no-progress --offline --min-severity low", calls)
        self.assertIn("RUST_LOG=warn", calls)
        self.assertIn(
            '-ignore ^unexpected key "queue" for "concurrency" section\\. '
            'expected one of "cancel-in-progress", "group"$',
            calls,
        )

        script_call = next(line for line in calls.splitlines()
                           if "shellcheck -- scripts/" in line)

        self.assertIn("scripts/checks/lint-workflows.sh", script_call)
        self.assertIn("scripts/checks/download-workflow-validator.sh", script_call)
        self.assertIn("scripts/output/command-output.sh", script_call)
        self.assertNotIn("\033", result.stderr)
        self.assertIn("shellcheck --shell bash -", calls)
        self.assertIn("echo fixture", calls)

        groups = (
            "1/5 - Validate CI gate contracts",
            "2/5 - Prepare pinned workflow validators",
            "3/5 - Validate workflows",
            "4/5 - Validate local actions",
            "5/5 - Validate tooling scripts",
        )
        positions = []

        for heading in groups:
            marker = f"[RUN] {heading}\n"

            self.assertEqual(result.stderr.count(marker), 1)

            positions.append(result.stderr.index(marker))

        self.assertEqual(positions, sorted(positions))

        gate_start = result.stderr.index("[RUN] CI gate regressions (offline)\n")
        gate_end = result.stderr.index("[OK] CI gate regressions (offline)\n")

        self.assertIn("Ran 34 tests", result.stderr[gate_start:gate_end])
        self.assertTrue(result.stderr.startswith(
            "[RUN] 1/5 - Validate CI gate contracts\n"
            "  [RUN] CI gate regressions (offline)\n",
        ))
        self.assertIn(
            "  [OK] CI gate regressions (offline)\n"
            "[OK] 1/5 - Validate CI gate contracts\n\n"
            "[RUN] 2/5 - Prepare pinned workflow validators\n",
            result.stderr,
        )

        for stage in (
            "1/5 - Validate CI gate contracts",
            "2/5 - Prepare pinned workflow validators",
            "3/5 - Validate workflows",
            "4/5 - Validate local actions",
            "5/5 - Validate tooling scripts",
        ):
            self.assertIn(f"[OK] {stage}\n", result.stderr)

        self.assertRegex(
            result.stderr,
            r"\n    Ran 34 tests in [^\n]+\n  \[OK\] CI gate regressions \(offline\)\n",
        )
        self.assertNotIn("\nOK\n", result.stderr)
        self.assertNotIn("\n  OK\n", result.stderr)
        self.assertIn("\n    WARN: fixture warning remains visible\n", result.stderr)
        self.assertIn("\n    No findings to report.", "\n" + result.stdout)

        for label in (
            "Composite action shell regressions (offline)",
            "Pre-tool guard regressions (offline)",
            "Composer cache mount regressions (offline)",
            "Analyzer job and gate regressions (offline)",
            "Core workflow script regressions (offline)",
            "Standalone workflow script regressions (offline)",
            "Automatic PR rebase regressions (offline)",
            "Mechanical documentation conflict regressions (offline)",
            "AI conflict workflow regressions (offline)",
            "Docker maintenance workflow regressions (offline)",
            "CVE remediation regressions (offline)",
            "Composer package update regressions (offline)",
            "Session start hook regressions (offline)",
        ):
            self.assertRegex(
                result.stderr,
                rf"\[RUN\] {re.escape(label)}\n    \.\n    Ran 1 test in [^\n]+\n"
                rf"  \[OK\] {re.escape(label)}\n",
            )

        self.assertIn(
            "\n    .github/actions/example/action.yml: step 1 (Fixture shell)\n",
            result.stdout + result.stderr,
        )
        self.assertIn(
            f"\n  [RUN] Prepare and verify actionlint {FIXTURE_TAGS['ACTIONLINT']}\n"
            f"  [OK] Prepare and verify actionlint {FIXTURE_TAGS['ACTIONLINT']}\n\n"
            f"  [RUN] Prepare and verify ShellCheck {FIXTURE_TAGS['SHELLCHECK']}\n"
            f"  [OK] Prepare and verify ShellCheck {FIXTURE_TAGS['SHELLCHECK']}\n",
            result.stderr,
        )
        self.assertNotIn("\n\n\n", result.stderr)
        self.assertTrue(result.stderr.endswith(
            "[OK] 5/5 - Validate tooling scripts\n",
        ))

    def test_gate_regression_failure_is_labeled_and_stops_before_downloads(self):
        (self.root / "scripts/ci/tests/ci-gates-test.py").write_text(
            "import sys\n"
            "print('fixture gate diagnostic', file=sys.stderr)\n"
            "sys.exit(7)\n",
        )

        result, calls = self.run_script(PRESERVE_GATE_SUITE="1")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[RUN] CI gate regressions (offline)\n", result.stderr)
        self.assertIn("  fixture gate diagnostic\n", result.stderr)
        self.assertIn(
            "  fixture gate diagnostic\n  [FAIL] CI gate regressions (offline)",
            result.stderr,
        )
        self.assertIn("[FAIL] CI gate regressions (offline) (exit 7)\n", result.stderr)
        self.assertNotIn("[RUN] 2/5", result.stderr)
        self.assertEqual(calls, "")

    def test_nested_runner_preserves_results_diagnostics_and_suite_arguments(self):
        suite = self.root / "scripts/checks/tests/example.py"

        suite.write_text(
            "import sys\nimport unittest\n"
            "argument = sys.argv.pop(1)\n"
            "class Example(unittest.TestCase):\n"
            "    def test_example(self):\n"
            "        print('OK')\n"
            "        if argument == 'skip': self.skipTest('fixture skip')\n"
            "        self.assertEqual(argument, 'success', 'fixture assertion')\n"
            "if __name__ == '__main__': unittest.main()\n",
        )

        for argument, status in (("success", 0), ("skip", 0), ("failure", 1)):
            with self.subTest(argument=argument):
                result = subprocess.run(
                    ["python3", str(self.root / "scripts/tests/run-workflow-tests.py"),
                     str(suite), argument],
                    cwd=self.root, text=True, capture_output=True, check=False,
                    timeout=10,
                )

                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(result.stdout, "OK\n")
                self.assertIn("  Ran 1 test", result.stderr)
                self.assertTrue(all(
                    not line or line.startswith("  ")
                    for line in result.stderr.splitlines()
                ))
                self.assertNotIn("\n  OK\n", result.stderr)

                if argument == "skip":
                    self.assertIn("skipped=1", result.stderr)

                if argument == "failure":
                    self.assertIn("fixture assertion", result.stderr)
                    self.assertIn("FAILED (failures=1)", result.stderr)

    def test_failures_stop_the_stage_and_preserve_exit_code(self):
        for tool in ("curl", "sha256sum", "actionlint", "zizmor", "action-validator", "shellcheck"):
            with self.subTest(tool=tool):
                # The download and checksum failure cases need a cold cache.
                for cached in self.root.glob("build/cache/workflow-validators/**/*"):
                    if cached.is_file():
                        cached.unlink()

                result, calls = self.run_script(FAIL_TOOL=tool)

                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertIn(f"fixture failure: {tool}", result.stderr)
                self.assertIn("[FAIL]", result.stderr)

                if tool == "curl":
                    self.assertNotIn("sha256sum", calls)

                if tool in ("curl", "sha256sum"):
                    self.assertNotIn("[OK] Prepare and verify actionlint", result.stderr)

    def test_ci_entrypoint_shell_findings_block_validation(self):
        scripts = (
            "scripts/checks/download-workflow-validator.sh",
            "scripts/checks/check-action-updates.sh",
            "scripts/ci/ci-docker-hub-auth.sh",
            "scripts/ci/ci-action-update-status.sh",
            "scripts/ci/ci-run-analyzer.sh",
            "scripts/docker/docker-images.sh",
            "scripts/docker/sync-doctrine-mariadb.sh",
            "scripts/docker/sync-ci-mariadb.sh",
            "scripts/docker/prepare-php-minor-pr.sh",
            "scripts/docker/prepare-image-update-pr.sh",
            "scripts/docker/select-maintenance-pr-auth.sh",
            "scripts/docker/php-minor-pr-outcome.sh",
            "scripts/docker/image-update-overview.sh",
            "scripts/sync-composer-php.sh",
            "scripts/make/make.sh",
            "scripts/checks/check-security.sh",
            "scripts/reports/prepare-sonar-reports.sh",
            "docker-entrypoint.sh",
            "docker/bash/make.sh",
            "scripts/make/tests/new-test.sh",
        )

        for script in scripts:
            path = self.root / script
            path.parent.mkdir(parents=True, exist_ok=True)

            if not path.exists():
                path.write_text("#!/usr/bin/env bash\nexit 0\n")

        result, calls = self.run_script(FAIL_SHELLCHECK_SCRIPT=scripts[0])

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn(f"fixture shell finding: {scripts[0]}", result.stderr)
        self.assertIn("[FAIL] Repository shell scripts (ShellCheck)", result.stderr)
        self.assertNotIn("[RUN] Composer cache mount regressions", result.stderr)

        shellcheck_calls = [
            shlex.split(line) for line in calls.splitlines()
            if "shellcheck -- " in line
        ]
        self.assertTrue(shellcheck_calls, calls)

        shellcheck_call = shellcheck_calls[-1]
        checked_scripts = shellcheck_call[shellcheck_call.index("--") + 1:]

        self.assertTrue(set(scripts).issubset(checked_scripts))

    def test_shell_discovery_handles_tracked_new_deleted_and_ignored_files(self):
        tracked = self.root / "tracked.sh"
        deleted = self.root / "deleted.sh"
        spaced = self.root / "new script.sh"
        leading_dash = self.root / "-option.sh"

        tracked.write_text("#!/bin/sh\nexit 0\n")
        deleted.write_text("#!/bin/sh\nexit 0\n")
        subprocess.run(["git", "add", "tracked.sh", "deleted.sh"], cwd=self.root, check=True)
        deleted.unlink()
        spaced.write_text("#!/bin/sh\nexit 0\n")
        leading_dash.write_text("#!/bin/sh\nexit 0\n")
        (self.root / ".gitignore").write_text("vendor/\n")
        (self.root / "vendor").mkdir()
        (self.root / "vendor/ignored.sh").write_text("invalid shell\n")

        result, calls = self.run_script(FAIL_SHELLCHECK_SCRIPT="new script.sh")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("fixture shell finding: new script.sh", result.stderr)
        self.assertIn("tracked.sh", calls)
        self.assertIn("shellcheck -- -option.sh", calls)
        self.assertNotIn("deleted.sh", calls)
        self.assertNotIn("vendor/ignored.sh", calls)

    def test_shell_discovery_failure_blocks_validation(self):
        git = self.root / "bin/git"

        git.write_text("#!/bin/sh\necho 'fixture git failure' >&2\nexit 9\n")
        git.chmod(0o755)

        result, _ = self.run_script()

        self.assertEqual(result.returncode, 9, result.stderr)
        self.assertIn("fixture git failure", result.stderr)
        self.assertNotIn("[RUN] Repository shell scripts", result.stderr)

    def test_empty_shell_inventory_blocks_validation(self):
        git = self.root / "bin/git"

        git.write_text("#!/bin/sh\nexit 0\n")
        git.chmod(0o755)
        result, _ = self.run_script()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Expected repository shell scripts were not found.", result.stderr)
        self.assertNotIn("[RUN] Repository shell scripts", result.stderr)

    def test_warm_cache_is_verified_without_downloads(self):
        cold, cold_calls = self.run_script()

        self.assertEqual(cold.returncode, 0, cold.stderr)
        self.assertEqual(cold_calls.count("curl "), 4)

        warm, warm_calls = self.run_script()

        self.assertEqual(warm.returncode, 0, warm.stderr)
        self.assertNotIn("curl ", warm_calls)
        self.assertEqual(warm_calls.count("sha256sum --check --quiet"), 4)
        self.assertEqual(warm_calls.count("tar "), 3)
        self.assertIn("action-validator .github/actions/example/action.yml", warm_calls)

        cached = list(self.root.glob("build/cache/workflow-validators/linux-amd64/*"))

        self.assertEqual(len(cached), 4)
        self.assertTrue(all(len(path.name) == 64 for path in cached))

    def test_cold_downloads_have_bounded_connection_transfer_and_retries(self):
        result, calls = self.run_script()

        self.assertEqual(result.returncode, 0, result.stderr)

        downloads = [shlex.split(line) for line in calls.splitlines()
                     if line.startswith("curl ")]

        self.assertEqual(len(downloads), 4)

        for arguments in downloads:
            with self.subTest(url=arguments[-3]):
                for option, value in (
                    ("--connect-timeout", "10"), ("--max-time", "60"),
                    ("--retry", "3"), ("--retry-max-time", "120"),
                ):
                    self.assertEqual(arguments.count(option), 1)
                    self.assertEqual(arguments[arguments.index(option) + 1], value)

                self.assertIn("--fail", arguments)
                self.assertIn("--show-error", arguments)

    def test_timeout_preserves_status_and_cleans_partial_download_without_caching(self):
        temporary = self.root / "downloads"

        temporary.mkdir()

        result, calls = self.run_script(CURL_TIMEOUT="1", TMPDIR=str(temporary))

        self.assertEqual(result.returncode, 28, result.stderr)
        self.assertIn("\n    curl: (28) fixture transfer timed out\n", result.stderr)
        self.assertNotIn("\ncurl:", result.stderr)
        self.assertIn("[FAIL] Prepare and verify actionlint", result.stderr)
        self.assertNotIn("[OK] Prepare and verify actionlint", result.stderr)
        self.assertEqual(calls.count("curl "), 1)
        self.assertNotIn("sha256sum", calls)
        self.assertNotIn("tar ", calls)
        self.assertNotIn("actionlint -shellcheck", calls)
        self.assertEqual(list(temporary.iterdir()), [])
        self.assertEqual(list(self.root.glob("build/cache/workflow-validators/**/*")), [])

    def test_corrupt_cached_download_fails_before_extraction_or_execution(self):
        first, _ = self.run_script()

        self.assertEqual(first.returncode, 0, first.stderr)

        for cached in self.root.glob("build/cache/workflow-validators/linux-amd64/*"):
            cached.write_text("corrupt")

        result, calls = self.run_script()

        self.assertEqual(result.returncode, 9, result.stderr)
        self.assertIn("\n    fixture checksum mismatch\n", result.stderr)
        self.assertNotIn("curl ", calls)
        self.assertNotIn("tar ", calls)
        self.assertNotIn("actionlint -shellcheck", calls)

    def test_platform_and_checksum_changes_cannot_reuse_wrong_download(self):
        first, _ = self.run_script()

        self.assertEqual(first.returncode, 0, first.stderr)

        arm, arm_calls = self.run_script(FIXTURE_ARCH="aarch64")

        self.assertEqual(arm.returncode, 0, arm.stderr)
        self.assertEqual(arm_calls.count("curl "), 4)
        self.assertEqual(len(list(self.root.glob(
            "build/cache/workflow-validators/linux-arm64/*",
        ))), 4)

        pins = json.loads(self.pins_file.read_text())
        original = pins["ACTIONLINT"]["sha256"]["amd64"]
        changed_checksum = ("0" if original[0] != "0" else "1") + original[1:]

        pins["ACTIONLINT"]["sha256"]["amd64"] = changed_checksum
        self.pins_file.write_text(json.dumps(pins))

        changed, changed_calls = self.run_script()

        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertEqual(changed_calls.count("curl "), 1)
        self.assertTrue((
            self.root / "build/cache/workflow-validators/linux-amd64" / changed_checksum
        ).is_file())

    def test_manifest_drives_release_urls_and_platform_checksums(self):
        pins = json.loads(self.pins_file.read_text())

        for machine, arch, shell_arch, target in (
            ("x86_64", "amd64", "x86_64", "x86_64-unknown-linux-gnu"),
            ("aarch64", "arm64", "aarch64", "aarch64-unknown-linux-gnu"),
        ):
            with self.subTest(machine=machine):
                result, calls = self.run_script(FIXTURE_ARCH=machine)

                self.assertEqual(result.returncode, 0, result.stderr)

                artifacts = {
                    "ACTIONLINT": f"actionlint_{FIXTURE_TAGS['ACTIONLINT'][1:]}_linux_{arch}.tar.gz",
                    "SHELLCHECK": f"shellcheck-{FIXTURE_TAGS['SHELLCHECK']}.linux.{shell_arch}.tar.gz",
                    "VALIDATOR": f"action-validator_linux_{arch}",
                    "ZIZMOR": f"zizmor-{target}.tar.gz",
                }

                for tool, artifact in artifacts.items():
                    pin = pins[tool]
                    expected_url = (
                        f"https://github.com/{pin['repository']}/releases/download/"
                        f"{pin['tag']}/{artifact}"
                    )

                    self.assertIn(expected_url, calls)
                    self.assertTrue((
                        self.root / f"build/cache/workflow-validators/linux-{arch}"
                        / pin["sha256"][arch]
                    ).is_file())

    def prepare_release_fixture(self):
        """Build two synthetic releases per tool, using real tar and SHA-256."""
        (self.root / ".gitignore").write_text("__pycache__/\n")

        for name in ("tar", "sha256sum"):
            (self.root / "bin" / name).unlink()

        shutil.copyfile(
            ROOT / "scripts/checks/check-action-updates.sh",
            self.root / "scripts/checks/check-action-updates.sh",
        )

        downloads = {}
        refs = {}
        releases = []

        for revision in (1, 2):
            pins = json.loads(self.pins_file.read_text())

            for index, tool in enumerate(FIXTURE_TAGS, start=1):
                tag = f"v{index}.{revision}.0"
                pin = pins[tool]
                pin.update(
                    repository=f"fixture/{tool.lower()}", tag=tag,
                    commit=f"{index * 10 + revision:040x}",
                )

                remote = f"https://github.com/{pin['repository']}.git"

                refs[remote] = refs.get(remote, "") + f"{pin['commit']}\trefs/tags/{tag}\n"

                for arch, shell_arch, target in (
                    ("amd64", "x86_64", "x86_64-unknown-linux-gnu"),
                    ("arm64", "aarch64", "aarch64-unknown-linux-gnu"),
                ):
                    artifact, member = {
                        "ACTIONLINT": (f"actionlint_{tag[1:]}_linux_{arch}.tar.gz", "actionlint"),
                        "SHELLCHECK": (
                            f"shellcheck-{tag}.linux.{shell_arch}.tar.gz",
                            f"shellcheck-{tag}/shellcheck",
                        ),
                        "VALIDATOR": (f"action-validator_linux_{arch}", None),
                        "ZIZMOR": (f"zizmor-{target}.tar.gz", "zizmor"),
                    }[tool]
                    marker = f"{tool} {tag} {arch}"
                    binary = (
                        self.fixture.read_text()
                        + f"\nprintf 'release {marker}\\n' >> \"$CALLS\"\n"
                    ).encode()
                    payload = io.BytesIO()

                    if member is None:
                        payload.write(binary)
                    else:
                        with tarfile.open(fileobj=payload, mode="w:gz") as archive:
                            info = tarfile.TarInfo(member)
                            info.mode = 0o755
                            info.size = len(binary)

                            archive.addfile(info, io.BytesIO(binary))

                    data = payload.getvalue()
                    pin["sha256"][arch] = hashlib.sha256(data).hexdigest()

                    asset = self.root / "releases" / tool / tag / arch

                    asset.parent.mkdir(parents=True, exist_ok=True)
                    asset.write_bytes(data)
                    downloads[
                        f"https://github.com/{pin['repository']}/releases/download/{tag}/{artifact}"
                    ] = str(asset)

            releases.append(pins)

        (self.root / "downloads.json").write_text(json.dumps(downloads))
        (self.root / "refs.json").write_text(json.dumps(refs))

        curl = self.root / "bin/curl"

        curl.write_text(
            "#!/usr/bin/env python3\n"
            "import json, pathlib, shutil, sys\n"
            "root = pathlib.Path(__file__).resolve().parents[1]\n"
            "arguments = sys.argv[1:]\n"
            "url = arguments[-3]\n"
            "assert arguments[-2] == '--output', arguments\n"
            "assets = json.loads((root / 'downloads.json').read_text())\n"
            "with (root / 'calls').open('a') as calls:\n"
            "    calls.write('curl ' + url + '\\n')\n"
            "shutil.copyfile(assets[url], arguments[-1])\n"
        )

        git = self.root / "bin/upstream-git"

        git.write_text(
            "#!/usr/bin/env python3\n"
            "import json, pathlib, sys\n"
            "root = pathlib.Path(__file__).resolve().parents[1]\n"
            "assert sys.argv[1:3] == ['ls-remote', '--tags'], sys.argv\n"
            "assert len(sys.argv) == 4, sys.argv\n"
            "refs = json.loads((root / 'refs.json').read_text())\n"
            "sys.stdout.write(refs[sys.argv[3]])\n"
        )

        curl.chmod(0o755)
        git.chmod(0o755)
        self.pins_file.write_text(json.dumps(releases[0]))

        return releases

    def run_release_discovery(self, mode="--tools-only"):
        """Exercise the real discovery entrypoint, rejecting unknown upstreams."""
        return subprocess.run(
            ["bash", "scripts/checks/check-action-updates.sh", mode],
            cwd=self.root, env=dict(
                os.environ, GIT_BIN=str(self.root / "bin/upstream-git"),
                COLOR="never", NO_COLOR="1",
                TOOL_PINS_FILE=str(self.pins_file),
                WORKFLOW_DIR=str(self.root / ".github/workflows"),
                ACTIONS_DIR=str(self.root / ".github/actions"),
            ),
            text=True, capture_output=True, check=False, timeout=10,
        )

    def test_metadata_only_release_updates_discovery_execution_and_verified_cache(self):
        previous, updated = self.prepare_release_fixture()

        discovery = self.run_release_discovery()

        self.assertEqual(discovery.returncode, 1, discovery.stdout + discovery.stderr)

        for tool, pin in previous.items():
            self.assertIn(
                f"{pin['repository']} {pin['tag']} -> {updated[tool]['tag']}",
                discovery.stdout,
            )
            self.assertIn(updated[tool]["commit"], discovery.stdout)

        cold, cold_calls = self.run_script()

        self.assertEqual(cold.returncode, 0, cold.stderr)
        self.assertEqual(cold_calls.count("curl "), 4)

        for tool, pin in previous.items():
            self.assertIn(f"release {tool} {pin['tag']} amd64\n", cold_calls)

        subprocess.run(["git", "add", "scripts"], cwd=self.root, check=True)

        scripts_before = {
            path: path.read_bytes() for path in (self.root / "scripts").rglob("*")
            if path.suffix in (".sh", ".py")
        }

        self.pins_file.write_text(json.dumps(updated))

        inventory = self.run_release_discovery("--current-pins-md")
        discovery = self.run_release_discovery()

        self.assertEqual(inventory.returncode, 0, inventory.stderr)
        self.assertEqual(discovery.returncode, 0, discovery.stdout + discovery.stderr)
        self.assertNotIn("UPDATE AVAILABLE", discovery.stdout)

        labels = {
            "ACTIONLINT": "actionlint", "SHELLCHECK": "ShellCheck",
            "VALIDATOR": "action-validator", "ZIZMOR": "zizmor",
        }

        for tool, pin in updated.items():
            self.assertIn(f"{pin['repository']}@{pin['tag']}", inventory.stdout)
            self.assertIn(pin["commit"], inventory.stdout)
            self.assertIn(f"workflow-validators.json:{tool}", inventory.stdout)
            self.assertIn(
                f"Tool up-to-date: {pin['repository']} {pin['tag']} @ {pin['commit']}",
                discovery.stdout,
            )

        for machine, arch in (("x86_64", "amd64"), ("aarch64", "arm64")):
            with self.subTest(arch=arch):
                cold, cold_calls = self.run_script(FIXTURE_ARCH=machine)
                warm, warm_calls = self.run_script(FIXTURE_ARCH=machine)

                for result, calls in ((cold, cold_calls), (warm, warm_calls)):
                    self.assertEqual(result.returncode, 0, result.stderr)

                    for tool, pin in updated.items():
                        self.assertIn(f"release {tool} {pin['tag']} {arch}\n", calls)
                        self.assertIn(
                            f"[OK] Prepare and verify {labels[tool]} {pin['tag']}\n",
                            result.stderr,
                        )
                        self.assertNotIn(f"release {tool} {previous[tool]['tag']}", calls)

                        cached = (
                            self.root / f"build/cache/workflow-validators/linux-{arch}"
                            / pin["sha256"][arch]
                        )

                        self.assertEqual(hashlib.sha256(cached.read_bytes()).hexdigest(),
                                         pin["sha256"][arch])

                self.assertEqual(cold_calls.count("curl "), 4)
                self.assertNotIn("curl ", warm_calls)

        changed = subprocess.run(
            ["git", "diff", "--name-only"], cwd=self.root,
            text=True, capture_output=True, check=True,
        )

        self.assertEqual(changed.stdout, "scripts/checks/workflow-validators.json\n")
        self.assertEqual(scripts_before, {
            path: path.read_bytes() for path in (self.root / "scripts").rglob("*")
            if path.suffix in (".sh", ".py")
        })

    def test_metadata_update_rejects_wrong_release_and_corrupt_cache_with_real_checksums(self):
        previous, updated = self.prepare_release_fixture()

        pins = json.loads(json.dumps(updated))

        pins["ACTIONLINT"]["sha256"]["amd64"] = previous["ACTIONLINT"]["sha256"]["amd64"]
        self.pins_file.write_text(json.dumps(pins))

        rejected, calls = self.run_script()

        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("[FAIL] Prepare and verify actionlint", rejected.stderr)
        self.assertIn("checksum", rejected.stderr.lower())
        self.assertEqual(calls.count("curl "), 1)
        self.assertNotIn("release ", calls)
        self.assertEqual(list(self.root.glob("build/cache/workflow-validators/**/*")), [])

        self.pins_file.write_text(json.dumps(updated))

        accepted, _ = self.run_script()

        self.assertEqual(accepted.returncode, 0, accepted.stderr)

        cached = (
            self.root / "build/cache/workflow-validators/linux-amd64"
            / updated["ACTIONLINT"]["sha256"]["amd64"]
        )

        cached.write_bytes(b"corrupted cached release")

        rejected, calls = self.run_script()

        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("[FAIL] Prepare and verify actionlint", rejected.stderr)
        self.assertNotIn("curl ", calls)
        self.assertNotIn("release ", calls)

    def test_metadata_update_keeps_tag_commit_and_manifest_failures_explicit(self):
        _, updated = self.prepare_release_fixture()

        wrong_commit = json.loads(json.dumps(updated))

        wrong_commit["ACTIONLINT"]["commit"] = "f" * 40

        malformed = json.loads(json.dumps(updated))

        del malformed["ZIZMOR"]["sha256"]["arm64"]

        for pins, diagnostic in (
            (wrong_commit, "Tool tag/SHA mismatch"),
            (malformed, "Invalid workflow tool pins"),
        ):
            with self.subTest(diagnostic=diagnostic):
                self.pins_file.write_text(json.dumps(pins))

                discovery = self.run_release_discovery()

                self.assertEqual(discovery.returncode, 2, discovery.stdout + discovery.stderr)
                self.assertIn(diagnostic, discovery.stdout + discovery.stderr)

        rejected, calls = self.run_script()

        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("Invalid workflow tool pins", rejected.stderr)
        self.assertNotIn("curl ", calls)
        self.assertNotIn("release ", calls)

    def test_invalid_manifest_fails_before_downloads(self):
        original = self.pins_file.read_text()
        extra = json.loads(original)

        extra["EXTRA"] = extra["ACTIONLINT"]

        cases = [
            ("{invalid", "Invalid workflow tool pins"),
            (json.dumps(extra), "Unexpected workflow validator pins: EXTRA"),
        ]

        for tool in FIXTURE_TAGS:
            missing = json.loads(original)

            del missing[tool]
            cases.append((json.dumps(missing), f"Missing workflow validator pins: {tool}"))

        for content, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                self.pins_file.write_text(content)

                result, calls = self.run_script()

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("curl ", calls)
                self.assertNotIn("sha256sum ", calls)

        self.pins_file.unlink()

        result, calls = self.run_script()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid workflow tool pins", result.stderr)
        self.assertNotIn("curl ", calls)

    def test_failed_download_or_checksum_never_populates_cache(self):
        for tool in ("curl", "sha256sum"):
            with self.subTest(tool=tool):
                result, _ = self.run_script(FAIL_TOOL=tool)

                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertEqual(list(self.root.glob(
                    "build/cache/workflow-validators/**/*",
                )), [])

    def test_explicit_debug_logging_is_preserved(self):
        result, calls = self.run_script(RUST_LOG="debug", COLOR="always", NO_COLOR="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("RUST_LOG=debug", calls)
        self.assertNotIn("\033", result.stderr)

    def test_cache_regression_failure_blocks_validation(self):
        result, _ = self.run_script(CACHE_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Composer cache mount regressions (offline)", result.stderr)
        self.assertNotIn("[OK] Composer cache mount regressions (offline)", result.stderr)

    def test_analyzer_regression_failure_blocks_validation(self):
        result, _ = self.run_script(ANALYZER_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Analyzer job and gate regressions (offline)", result.stderr)
        self.assertNotIn("[OK] Analyzer job and gate regressions (offline)", result.stderr)

    def test_docker_workflow_regression_failure_blocks_validation(self):
        result, _ = self.run_script(DOCKER_WORKFLOW_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Docker maintenance workflow regressions (offline)", result.stderr)
        self.assertNotIn("[OK] Docker maintenance workflow regressions (offline)", result.stderr)

    def test_cve_regression_failure_blocks_validation(self):
        result, _ = self.run_script(CVE_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] CVE remediation regressions (offline)", result.stderr)
        self.assertNotIn("[OK] CVE remediation regressions (offline)", result.stderr)

    def test_session_start_regression_failure_blocks_validation(self):
        result, _ = self.run_script(SESSION_START_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Session start hook regressions (offline)", result.stderr)
        self.assertNotIn("[OK] Session start hook regressions (offline)", result.stderr)

    def test_composer_update_regression_failure_blocks_validation(self):
        result, _ = self.run_script(COMPOSER_UPDATE_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Composer package update regressions (offline)", result.stderr)
        self.assertNotIn("[OK] Composer package update regressions (offline)", result.stderr)
        self.assertNotIn("[OK] 5/5", result.stderr)

    def test_composer_suite_loads_recipe_tests_and_propagates_failures(self):
        suite = Path("scripts/checks/tests/composer-updates-test.py")
        shutil.copyfile(ROOT / suite, self.root / suite)
        recipe_suite = self.root / "scripts/checks/tests/recipe-updates-test.py"
        recipe_suite.write_text(
            "import os\nimport unittest\n"
            "class RecipeUpdatesTest(unittest.TestCase):\n"
            "    def test_fixture(self):\n"
            "        self.assertNotEqual(os.environ.get('RECIPE_TEST_FAIL'), '1')\n"
        )

        for runner in (
            [sys.executable, str(suite)],
            [sys.executable, "scripts/tests/run-workflow-tests.py", str(suite)],
        ):
            for fail in ("0", "1"):
                with self.subTest(runner=runner, fail=fail):
                    result = subprocess.run(
                        [*runner, "RecipeUpdatesTest.test_fixture"],
                        cwd=self.root,
                        env=dict(os.environ, RECIPE_TEST_FAIL=fail),
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=30,
                    )

                    self.assertEqual(result.returncode, int(fail), result.stderr)
                    self.assertIn("Ran 1 test", result.stderr)

        recipe_suite.unlink()
        missing = subprocess.run(
            [sys.executable, "scripts/tests/run-workflow-tests.py", str(suite)],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("recipe-updates-test.py", missing.stderr)

    def test_extracted_workflow_regression_failures_block_validation(self):
        for variable, label in (
            ("CORE_WORKFLOW_TEST_EXIT", "Core workflow script regressions (offline)"),
            ("STANDALONE_WORKFLOW_TEST_EXIT", "Standalone workflow script regressions (offline)"),
            ("AUTO_REBASE_TEST_EXIT", "Automatic PR rebase regressions (offline)"),
            ("CONFLICT_POLICY_TEST_EXIT", "Mechanical documentation conflict regressions (offline)"),
            ("AI_CONFLICT_TEST_EXIT", "AI conflict workflow regressions (offline)"),
        ):
            with self.subTest(suite=variable):
                result, _ = self.run_script(**{variable: "7"})

                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertIn("[FAIL] " + label, result.stderr)
                self.assertNotIn("[OK] " + label, result.stderr)
                self.assertNotIn("[OK] 5/5", result.stderr)

    def test_composite_shell_regression_failure_blocks_validation(self):
        result, _ = self.run_script(COMPOSITE_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Composite action shell regressions (offline)", result.stderr)
        self.assertNotIn("[RUN] 5/5", result.stderr)

    def test_pre_tool_guard_regression_failure_blocks_validation(self):
        result, _ = self.run_script(PRE_TOOL_GUARD_TEST_EXIT="7")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("[FAIL] Pre-tool guard regressions (offline)", result.stderr)
        self.assertNotIn("[RUN] Repository shell scripts (ShellCheck)", result.stderr)

    def test_invalid_composite_metadata_blocks_shell_validation(self):
        (self.root / ".github/actions/example/action.yml").write_text("runs: [")

        result, _ = self.run_script(REAL_GATE_SUITE="1")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[FAIL] CI gate regressions (offline)", result.stderr)
        self.assertIn("yaml.parser.ParserError", result.stderr)
        self.assertNotIn("[RUN] Local composite action shell (ShellCheck)", result.stderr)
        self.assertNotIn("[RUN] 5/5", result.stderr)


if __name__ == "__main__":
    unittest.main()
