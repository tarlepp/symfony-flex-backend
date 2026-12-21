#!/usr/bin/env python3
"""Exercise standalone workflow phases and their actual YAML callers offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#     make test-standalone-workflow-steps
#   To run only this suite from the repository root inside the container:
#     python3 scripts/ci/tests/standalone-workflow-steps-test.py
#
# Requirements:
#   Python 3, PyYAML, Bash, and standard Linux tools.
#
# Details:
#   External commands are mocked; no image update, synchronization, network
#   access, or Git mutation occurs.
#
# Callers:
#   Makefile:
#     - `test-standalone-workflow-steps` target.
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

import os
from pathlib import Path
import shutil
import subprocess
import unittest
import uuid

import yaml


ROOT = Path(__file__).resolve().parents[3]
HELPER = "scripts/ci/standalone-workflow-steps.sh"
WORKFLOWS = ROOT / ".github/workflows"
ACTION = ROOT / ".github/actions/php-bootstrap/action.yml"


def load_steps(path):
    """Return all job steps or composite action steps from a real YAML file."""
    data = yaml.safe_load(path.read_text())

    if "jobs" in data:
        return [step for job in data["jobs"].values() for step in job["steps"]]

    return data["runs"]["steps"]


class StandaloneWorkflowStepsTest(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / "scripts/ci/tests" / (".standalone-fixture-" + uuid.uuid4().hex)

        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)

        self.bin = self.root / "bin"

        self.bin.mkdir()

        self.summary = self.root / "summary"
        self.output = self.root / "output"

        self.env = dict(
            os.environ,
            PATH=f"{self.bin}:{os.environ['PATH']}",
            RUNNER_TEMP=str(self.root),
            GITHUB_STEP_SUMMARY=str(self.summary),
            GITHUB_OUTPUT=str(self.output),
            EVENT_NAME="schedule",
            PRIOR_STATUS="success",
        )

    def stub(self, name, body):
        path = self.bin / name

        path.write_text("#!/bin/bash\n" + body)
        path.chmod(0o755)

    def step(self, path, name):
        return next(step for step in load_steps(path) if step.get("name") == name)

    def run_step(self, path, name, **env):
        """Run the exact YAML shell body using the GitHub Bash failure policy."""
        command = self.step(path, name)["run"]

        return subprocess.run(
            ["/bin/bash", "-eo", "pipefail", "-c", command],
            cwd=ROOT, env=dict(self.env, **env), text=True, capture_output=True,
            check=False, timeout=10,
        )

    def test_readiness_pipeline_captures_both_streams_and_failure(self):
        self.stub(
            "bash",
            'if [ "$1" = scripts/ci/standalone-workflow-steps.sh ]; then exec /bin/bash "$@"; fi\n'
            '[ "$*" = "scripts/docker/docker-images.sh check-php-minor --prepare" ] || exit 64\n'
            'printf "args=%s summary=%s\\n" "$*" "$GITHUB_STEP_SUMMARY"\n'
            'echo stderr-line >&2\nexit "${CHECK_EXIT:-0}"\n',
        )

        workflow = WORKFLOWS / "docker-image-updates.yml"
        name = "Check the next PHP minor against locked platform requirements"

        for status in ("0", "7"):
            result = self.run_step(workflow, name, CHECK_EXIT=status)

            self.assertEqual(result.returncode, int(status), result.stderr)

            log = (self.root / "php-minor-readiness.log").read_text()

            self.assertIn("scripts/docker/docker-images.sh check-php-minor --prepare", log)
            self.assertIn(f"summary={self.root}/php-minor-readiness.md", log)
            self.assertIn("stderr-line", log)
            self.assertEqual(result.stdout, log)

        self.stub("tee", 'cat >/dev/null\nexit 9\n')

        result = self.run_step(workflow, name)

        self.assertEqual(result.returncode, 9)

    def test_sync_composer_pipeline_propagates_each_failure(self):
        self.stub("git", 'echo "$*" >&2\nprintf "Dockerfile contents\\n"\nexit "${GIT_EXIT:-0}"\n')
        self.stub(
            "docker",
            'printf "%s\\n" "$*" > "$MOCK_ARGS"\n'
            'cat > "$MOCK_INPUT"\nexit "${DOCKER_EXIT:-0}"\n',
        )

        workflow = WORKFLOWS / "docker-image-updates.yml"
        name = "Synchronize Composer with the PHP image"
        common = dict(MOCK_ARGS=str(self.root / "args"), MOCK_INPUT=str(self.root / "input"))

        for git_exit, docker_exit, expected in (("0", "0", 0), ("6", "0", 6), ("0", "8", 8)):
            result = self.run_step(workflow, name, GIT_EXIT=git_exit, DOCKER_EXIT=docker_exit, **common)

            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertIn("show HEAD:Dockerfile", result.stderr)
            self.assertEqual((self.root / "input").read_text(), "Dockerfile contents\n")
            self.assertEqual(
                (self.root / "args").read_text().strip(),
                "compose -f compose.yaml -f docker/ci-compose.yaml exec -T "
                "-e COMPOSER_HOME=/tmp/composer php bash scripts/sync-composer-php.sh",
            )

    def test_bootstrap_identity_writes_outputs(self):
        self.stub("id", 'case "$1" in -u) echo 123;; -g) echo 456;; *) exit 2;; esac\n')

        result = self.run_step(ACTION, "Read container user identity")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_text(), "uid=123\ngid=456\n")

    def test_readiness_report_and_issue_callers(self):
        self.stub("python3", 'printf "%s\\n" "$@"\nexit "${MOCK_EXIT:-0}"\n')

        workflow = WORKFLOWS / "docker-image-updates.yml"

        for name, script in (
            ("Publish PHP readiness evidence", "scripts/docker/php-minor-readiness-report.py"),
            ("Track confirmed PHP minor blockers", "scripts/docker/php-minor-issues.py"),
        ):
            with self.subTest(step=name):
                result = self.run_step(workflow, name, CHECK_OUTCOME="failure", MOCK_EXIT="7")

                self.assertEqual(result.returncode, 7)
                self.assertEqual(result.stdout.splitlines(), [
                    script, "--source", f"{self.root}/php-minor-readiness.md",
                    "--log", f"{self.root}/php-minor-readiness.log", "--outcome", "failure",
                ])

    def test_overview_callers_render_all_outcomes_and_fail_on_bad_destination(self):
        result_labels = {
            "success": "Passed", "failure": "Failed", "skipped": "Skipped",
            "unavailable": "Not available", "current": "Up to date",
        }
        cases = [
            ("action-updates.yml", {"UPDATES": "success", "UPDATE_RESULT": "current"},
             ("Action and workflow tool update check", "Update finding")),
            ("dependency-review.yml", {"REVIEW": "failure"}, ("Dependency review",)),
            ("codeql.yml", {"INITIALIZE": "success", "ANALYZE": "skipped"},
             ("CodeQL initialization", "Workflow analysis and upload")),
            ("scorecard.yml", {"ANALYSIS": "success", "ARTIFACT": "failure", "UPLOAD": "skipped"},
             ("Scorecard analysis", "SARIF artifact upload", "Code scanning upload")),
            ("vulnerability-scan.yml", {"BUILD": "success", "SARIF": "failure",
                                        "UPLOAD": "skipped", "SCAN": "unavailable"},
             ("Image build", "Trivy SARIF report", "Code scanning upload", "Blocking Trivy scan")),
        ]

        for filename, values, labels in cases:
            with self.subTest(workflow=filename):
                self.summary.write_text("existing\n")

                result = self.run_step(WORKFLOWS / filename, "Publish workflow run overview", **values)

                self.assertEqual(result.returncode, 0, result.stderr)

                text = self.summary.read_text()

                self.assertTrue(text.startswith("existing\n"))

                for label, value in zip(labels, values.values()):
                    self.assertIn(f"| {label} | {result_labels[value]} |", text)

                result = self.run_step(
                    WORKFLOWS / filename, "Publish workflow run overview",
                    GITHUB_STEP_SUMMARY=str(self.root / "missing" / "summary"), **values,
                )

                self.assertNotEqual(result.returncode, 0)

    def test_dependency_review_checkout_precedes_guard(self):
        steps = load_steps(WORKFLOWS / "dependency-review.yml")
        checkout = next(i for i, step in enumerate(steps) if step.get("name") == "Checkout Repository")
        guard = next(i for i, step in enumerate(steps) if step.get("name") == "Block draft pull requests")

        self.assertLess(checkout, guard)
        self.assertIs(steps[checkout]["with"]["persist-credentials"], False)
        self.assertEqual(steps[guard]["run"], "bash scripts/ci/ci-block-draft.sh dependency-review")
        self.assertIn("github.event.pull_request.draft", steps[guard]["if"])

    def test_unknown_phase_fails(self):
        result = subprocess.run(
            ["/bin/bash", str(ROOT / HELPER), "unknown"], cwd=ROOT, env=self.env,
            text=True, capture_output=True, check=False, timeout=10,
        )

        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
