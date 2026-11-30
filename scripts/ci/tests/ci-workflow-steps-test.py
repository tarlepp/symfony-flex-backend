#!/usr/bin/env python3
"""Exercise extracted core CI commands with offline Docker and Make fixtures."""

#
# Usage:
#   From the repository root on the Docker host:
#     make lint-workflows
#   Direct invocation from the repository root inside the PHP container:
#     python3 scripts/ci/tests/ci-workflow-steps-test.py
#
# Details:
#   Executes actual workflow callers in temporary fixtures. No services,
#   application commands, uploads, or real dependency updates are performed.
#
# Callers:
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/main.yml").read_text())


class WorkflowStepsTest(unittest.TestCase):
    def setUp(self):
        """Create isolated scripts and command stubs around real CI entrypoints."""
        self.temporary = tempfile.TemporaryDirectory(prefix="ci-workflow-steps-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

        for directory in ("scripts/ci", "scripts/make", "bin"):
            (self.root / directory).mkdir(parents=True)

        for name in ("ci-workflow-steps.sh", "ci-reporting.sh", "ci-block-draft.sh"):
            shutil.copyfile(ROOT / "scripts/ci" / name, self.root / "scripts/ci" / name)

        fixture = (
            'printf "%s\\0" "$KIND" "$@" >> "$CALLS"\nprintf "\\n" >> "$CALLS"\n'
            'if [[ "$KIND" == make ]]; then\n'
            '  echo "output:$1"\n'
            '  if [[ "$1" == "${FAIL_TARGET:-}" ]]; then exit 7; fi\n'
            'elif [[ "$KIND" == docker ]]; then exit "${DOCKER_EXIT:-0}"\n'
            'else exit "${SUMMARY_EXIT:-0}"; fi\n'
        )
        for relative, kind in (
            ("scripts/make/make.sh", "make"),
            ("scripts/ci/ci-statistics-summary.sh", "summary"),
            ("bin/docker", "docker"),
        ):
            path = self.root / relative

            path.write_text(f"#!/usr/bin/env bash\nset -euo pipefail\nKIND={kind}\n" + fixture)
            path.chmod(0o755)

        self.calls = self.root / "calls"
        self.environment = {
            **os.environ, "CALLS": str(self.calls), "RUNNER_TEMP": str(self.root),
            "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
            "BASE_SHA": "base; no shell expansion", "HEAD_SHA": "head with spaces",
            "GITHUB_OUTPUT": str(self.root / "output"),
            "GITHUB_STEP_SUMMARY": str(self.root / "summary"),
        }

    def run_step(self, job, name, **overrides):
        """Execute the checked-in YAML command against the isolated fixture."""
        step = next(item for item in WORKFLOW["jobs"][job]["steps"] if item.get("name") == name)

        self.calls.write_bytes(b"")
        return subprocess.run(
            ["bash", "-euo", "pipefail", "-c", step["run"]], cwd=self.root,
            env={**self.environment, **overrides}, text=True, capture_output=True, check=False,
        )

    def commands(self):
        """Read NUL-delimited arguments without losing spaces or shell punctuation."""
        return [
            [argument.decode() for argument in line.rstrip(b"\0").split(b"\0")]
            for line in self.calls.read_bytes().splitlines()
        ]

    def test_tooling_preserves_command_order_and_stops_on_each_failure(self):
        for failure, expected in (
            ("", ["make", "docker", "make"]),
            ("test-command-output", ["make"]),
            ("docker", ["make", "docker"]),
            ("lint-python", ["make", "docker", "make"]),
        ):
            with self.subTest(failure=failure):
                result = self.run_step(
                    "lint-configuration", "Check development tooling",
                    FAIL_TARGET=failure, DOCKER_EXIT="7" if failure == "docker" else "0",
                )
                calls = self.commands()

                self.assertEqual(result.returncode, 7 if failure else 0, result.stderr)
                self.assertEqual([call[0] for call in calls], expected)
                self.assertEqual(calls[0], ["make", "test-command-output"])

                if len(calls) > 1:
                    self.assertEqual(calls[1], [
                        "docker", "compose", "-f", "compose.yaml", "-f",
                        "docker/ci-compose.yaml", "exec", "-T", "php", "python3",
                        "scripts/checks/tests/check-workflow-tool-updates-test.py",
                    ])

                if len(calls) > 2:
                    self.assertEqual(calls[2], ["make", "lint-python"])

    def test_versions_preserve_capture_summary_arguments_and_failures(self):
        for failure, summary_status, expected in (("", "0", 0), ("tool-versions", "0", 7), ("", "9", 9)):
            with self.subTest(failure=failure, summary=summary_status):
                result = self.run_step(
                    "statistics", "Summarize selected tool versions",
                    FAIL_TARGET=failure, SUMMARY_EXIT=summary_status,
                )

                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual((self.root / "tool-versions.txt").read_text(), "output:tool-versions\n")
                self.assertEqual(result.stdout, "output:tool-versions\n")
                self.assertEqual(len(self.commands()), 1 if failure else 2)

                if not failure:
                    self.assertEqual(self.commands()[1], [
                        "summary", "versions", "Tool versions", str(self.root / "tool-versions.txt"),
                    ])

    def test_pr_change_arguments_remain_quoted(self):
        result = self.run_step("statistics", "Summarize PR changes by area")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.commands()[0], [
            "summary", "run", "PR changes by area", "docker", "compose", "-f",
            "compose.yaml", "-f", "docker/ci-compose.yaml", "exec", "-T", "php",
            "python3", "scripts/reports/project-stats.py", "--base",
            self.environment["BASE_SHA"], "--head", self.environment["HEAD_SHA"],
        ])

    def test_audit_and_metrics_preserve_docker_failure(self):
        for job, name, expected in (
            ("security-check", "Audit application and tool Composer lockfiles",
             ["python3", "scripts/docker/cve-remediation.py", "audit"]),
            ("test", "Create PhpMetrics report",
             ["python3", "scripts/ci/ci-test-reports.py", "validate-junit"]),
        ):
            with self.subTest(step=name):
                result = self.run_step(job, name, DOCKER_EXIT="8")

                self.assertEqual(result.returncode, 8, result.stderr)
                self.assertEqual(len(self.commands()), 1)
                self.assertEqual(self.commands()[0][-3:], expected)
                self.assertFalse((self.root / "phpmetrics-output.txt").exists())

    def test_coveralls_preserves_upload_failure(self):
        result = self.run_step(
            "report", "Report results to Coveralls (https://coveralls.io/github/tarlepp/symfony-flex-backend)",
            DOCKER_EXIT="11",
        )

        self.assertEqual(result.returncode, 11, result.stderr)
        self.assertEqual(self.commands()[0][-4:], [
            "php", "php", "./tools/06_php-coveralls/vendor/bin/php-coveralls", "-v",
        ])

    def test_draft_checks_follow_read_only_checkout(self):
        for path, job in ((ROOT / ".github/workflows/main.yml", "ci-result"),
                          (ROOT / ".github/workflows/dependency-review.yml", "dependency-review")):
            steps = yaml.safe_load(path.read_text())["jobs"][job]["steps"]
            guard = next(index for index, step in enumerate(steps)
                         if step.get("name") == "Block draft pull requests")
            checkout = next(index for index, step in enumerate(steps)
                            if str(step.get("uses", "")).startswith("actions/checkout@"))

            self.assertLess(checkout, guard)
            self.assertFalse(steps[checkout]["with"]["persist-credentials"])
            result = subprocess.run(
                ["bash", "-c", steps[guard]["run"]], cwd=self.root,
                env=self.environment, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 1)
            self.assertIn("::error::Draft pull requests require", result.stdout)

    def test_invalid_phases_fail_explicitly(self):
        for script in ("ci-workflow-steps.sh", "ci-reporting.sh", "ci-block-draft.sh", "ci-job-overview.sh"):
            for arguments in ([], ["unknown"], ["tooling", "extra"]):
                result = subprocess.run(
                    ["bash", str(ROOT / "scripts/ci" / script), *arguments],
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
