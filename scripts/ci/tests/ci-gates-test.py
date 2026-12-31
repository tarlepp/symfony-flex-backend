#!/usr/bin/env python3
"""Test CI gate decisions, workflow wiring, and job summaries offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#     make test-ci-gates
#   To run only this suite from the repository root inside the container:
#     python3 scripts/ci/tests/ci-gates-test.py
#
# Requirements:
#   Python 3, Bash, and standard Linux command-line tools.
#
# Details:
#   The suite reads the checked-out workflow definitions and runs local helper
#   scripts with simulated CI results. It does not run hosted jobs or build images.
#
# Callers:
#   Makefile:
#     - `test-ci-gates` target.
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py` before preparing validator binaries.

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

import yaml


WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/main.yml"
WORKFLOWS = WORKFLOW.parent
RESULT_LABELS = {
    "success": "Passed", "failure": "Failed", "cancelled": "Cancelled", "skipped": "Skipped",
    "skipped (expected)": "Skipped (expected)", "available": "Available", "not available": "Not available",
    "unavailable": "Not available", "eligible": "Eligible", "not eligible": "Not eligible",
    "current": "Up to date", "updates available": "Updates available", "incomplete": "Incomplete",
}


class CiGatesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Keep the original job text for assertions about workflow wiring."""
        cls.workflow = WORKFLOW.read_text()

        cls.jobs = dict(re.findall(
            r"^  ([\w-]+):\n(.*?)(?=^  [\w-]+:|\Z)",
            cls.workflow, re.MULTILINE | re.DOTALL,
        ))
        cls.parsed_jobs = yaml.safe_load(cls.workflow)["jobs"]
        cls.expanded_jobs = cls.jobs.copy()

        for kind in ("build", "scan"):
            development = f"docker-{kind}-development"
            production = f"docker-{kind}-production"
            if cls.parsed_jobs[development]["steps"] != cls.parsed_jobs[production]["steps"]:
                raise AssertionError(f"{production} must use the shared {kind} steps")

            steps = cls.jobs[development].split(f"    steps: &docker_{kind}_steps\n", 1)[1]
            cls.expanded_jobs[production] += "\n" + steps

    def test_daily_security_schedules_avoid_the_start_of_the_hour(self):
        for filename, cron in (
            ("main.yml", "23 0 * * *"),
            ("vulnerability-scan.yml", "37 12 * * *"),
        ):
            with self.subTest(workflow=filename):
                workflow = yaml.safe_load((WORKFLOWS / filename).read_text())

                self.assertEqual(workflow[True]["schedule"], [{"cron": cron}])
                self.assertIn("workflow_dispatch", workflow[True])

    def test_workflow_shell_logic_stays_in_scripts(self):
        def check_steps(steps, path):
            for step in steps:
                command = step.get("run")

                if command is None:
                    continue

                with self.subTest(path=path, step=step.get("name")):
                    self.assertIsInstance(command, str)
                    self.assertNotIn("\n", command.strip())

                    tokens = shlex.shlex(command, posix=True, punctuation_chars=";&|")

                    tokens.whitespace_split = True

                    self.assertFalse(
                        any(token in (";", "&", "&&", "|", "||", ";;") for token in tokens),
                        "Move executable shell logic into a named Bash script.",
                    )

        for path in sorted(WORKFLOWS.glob("*.yml")):
            data = yaml.safe_load(path.read_text())

            if path.name == "ai-conflict-proposals.lock.yml":
                source = path.with_name("ai-conflict-proposals.md").read_text()
                match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", source, re.DOTALL)
                self.assertIsNotNone(match)
                assert match is not None
                frontmatter, body = match.groups()
                authored = yaml.safe_load(frontmatter)
                metadata = json.loads(path.read_text().splitlines()[0].split(": ", 1)[1])

                # Only the pinned, paired compiler output has vendor shell steps.
                # Authored steps retain this test's single-command contract.
                self.assertEqual(metadata["compiler_version"], "v1.4.8")
                self.assertIs(metadata["strict"], True)
                self.assertNotIn("imports", authored)
                self.assertNotIn("${{", body)
                canonical = json.dumps(
                    {"frontmatter-text": frontmatter.strip()},
                    separators=(",", ":"), ensure_ascii=False,
                )
                self.assertEqual(
                    metadata["frontmatter_hash"],
                    hashlib.sha256(canonical.encode()).hexdigest(),
                )
                self.assertEqual(
                    metadata["body_hash"],
                    hashlib.sha256(body.strip().encode()).hexdigest(),
                )

                groups = list(authored["jobs"].items()) + list(authored["safe-outputs"]["jobs"].items())

                for name, job in groups:
                    steps = job.get("steps", [])
                    check_steps(steps, path.name)
                    compiled = data["jobs"][name.replace("-", "_")].get("steps", [])

                    for step in steps:
                        if "run" in step:
                            matches = [item for item in compiled if item.get("name") == step["name"]]
                            self.assertEqual(len(matches), 1)
                            self.assertEqual(matches[0]["run"], step["run"])

                check_steps(authored.get("steps", []), path.name)
                continue

            for item in data["jobs"].values():
                check_steps(item.get("steps", []), path.name)

        for path in sorted((WORKFLOW.parents[1] / "actions").rglob("action.yml")):
            data = yaml.safe_load(path.read_text())

            if data["runs"]["using"] == "composite":
                check_steps(data["runs"]["steps"], str(path))

    def test_conflict_dispatcher_grants_only_required_worker_permissions(self):
        dispatcher = yaml.safe_load((WORKFLOWS / "resolve-pr-conflicts.yml").read_text())
        caller = dispatcher["jobs"]["resolve"]
        self.assertEqual(caller["uses"], "./.github/workflows/ai-conflict-proposals.lock.yml")
        worker = yaml.safe_load((WORKFLOWS / "ai-conflict-proposals.lock.yml").read_text())
        ceiling = caller["permissions"]
        levels = {"none": 0, "read": 1, "write": 2}
        required = {}

        for name, job in worker["jobs"].items():
            permissions = job.get("permissions", worker.get("permissions", {}))
            self.assertIsInstance(permissions, dict)

            for scope, requested in permissions.items():
                with self.subTest(job=name, scope=scope):
                    self.assertLessEqual(
                        levels[requested], levels[ceiling.get(scope, "none")],
                        f"{name} requests {scope}: {requested} above the caller ceiling",
                    )

                if levels[requested] > levels[required.get(scope, "none")]:
                    required[scope] = requested

        self.assertEqual(ceiling, required, "Keep the permission ceiling minimal")

    def test_statistics_summary_preserves_output_and_failure(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-statistics-summary.sh"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary = root / "summary"
            environment = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary),
                           "COLOR": "always", "NATIVE_COLOR": "always", "NO_COLOR": ""}
            command = (
                "printf 'color=%s native=%s no_color=%s\\n```\\n' \"$COLOR\" \"$NATIVE_COLOR\" \"$NO_COLOR\"; "
                "echo diagnostic >&2; exit \"$1\""
            )

            for status in (0, 7):
                summary.write_text("")

                result = subprocess.run(
                    ["bash", str(helper), "run", "Example", "bash", "-c", command, "_", str(status)],
                    env=environment, text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, status)
                self.assertEqual(result.stdout, "color=never native=never no_color=1\n```\n")
                self.assertEqual(result.stderr, "diagnostic\n")
                self.assertIn("    color=never native=never no_color=1\n    ```\n", summary.read_text())
                self.assertEqual("Command failed" in summary.read_text(), status != 0)

                summary.write_text("")
                result = subprocess.run(
                    ["bash", str(helper), "run", "Example", "bash", "-c", command, "_", str(status)],
                    env={**environment, "STATISTICS_COLLAPSED": "true"},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, status)
                self.assertEqual(result.stdout, "color=never native=never no_color=1\n```\n")
                self.assertEqual(result.stderr, "diagnostic\n")

                expected_heading = (
                    "<details>\n<summary>Example</summary>\n\n" if status == 0 else
                    "<details open>\n<summary>Example · failed</summary>\n\n"
                )

                self.assertTrue(summary.read_text().startswith(expected_heading))
                self.assertIn("    color=never native=never no_color=1\n    ```\n", summary.read_text())
                self.assertEqual("Command failed" in summary.read_text(), status != 0)
                self.assertTrue(summary.read_text().endswith("\n</details>\n"))

            output = root / "output"

            output.write_text("first\nsecond\n")

            result = subprocess.run(
                ["bash", str(helper), "file", "Existing", str(output)],
                env=environment, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("## Existing\n\n    first\n    second\n", summary.read_text())

            summary.write_text("")
            result = subprocess.run(
                ["bash", str(helper), "file", "Existing", str(output)],
                env={**environment, "STATISTICS_COLLAPSED": "true"},
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                summary.read_text(),
                "<details>\n<summary>Existing</summary>\n\n    first\n    second\n\n\n</details>\n",
            )

            for source_status in ("success", "failure", "unknown"):
                with self.subTest(source_status=source_status):
                    summary.write_text("")
                    result = subprocess.run(
                        ["bash", str(helper), "file", "Existing", str(output)],
                        env={**environment, "STATISTICS_COLLAPSED": "true",
                             "STATISTICS_SOURCE_STATUS": source_status},
                        text=True, capture_output=True, check=False,
                    )

                    if source_status == "unknown":
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Invalid statistics source status", result.stderr)
                        self.assertEqual(summary.read_text(), "")
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertTrue(summary.read_text().startswith(
                            "<details open>\n<summary>Existing · failed</summary>\n"
                            if source_status == "failure" else "<details>\n<summary>Existing</summary>\n"
                        ))
                        self.assertEqual("Producing step failed" in summary.read_text(),
                                         source_status == "failure")
                        self.assertIn("    first\n    second\n", summary.read_text())

            output.unlink()

            result = subprocess.run(
                ["bash", str(helper), "file", "Missing", str(output)],
                env=environment, text=True, capture_output=True, check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing", result.stderr)

            result = subprocess.run(
                ["bash", str(helper), "run", "Example", "true"],
                env={**environment, "GITHUB_STEP_SUMMARY": str(root)},
                text=True, capture_output=True, check=False,
            )

            self.assertNotEqual(result.returncode, 0)

    def test_selected_statistics_require_complete_known_formats(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-statistics-summary.sh"
        fixtures = {
            "versions": (
                "  PHP 8.5.12 (cli) (built: test)\n  PHP 8.5.12 (fpm-fcgi)\n"
                "  Symfony: v8.1.11\n    Composer version 2.11.1\n"
                "      phpunit/phpunit: 13.4.6\n      other/package: 1.0\n",
                ("PHP 8.5.12 (cli)", "Symfony: v8.1.11",
                 "Composer version 2.11.1", "phpunit/phpunit: 13.4.6"),
                ("fpm-fcgi", "other/package"),
            ),
            "insights": (
                "[CODE] 97.7 pts within 10094 lines\n[COMPLEXITY] 95.5 pts\n"
                "[ARCHITECTURE] 100 pts\n[MISC] 100 pts on coding style\n"
                "• [Code] detailed findings\n",
                ("[CODE]", "[COMPLEXITY]", "[ARCHITECTURE]", "[MISC]"),
                ("detailed findings",),
            ),
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input"
            summary = root / "summary"

            for mode, (fixture, expected, excluded) in fixtures.items():
                with self.subTest(mode=mode):
                    source.write_text(fixture)
                    summary.write_text("")
                    command = ["bash", str(helper), mode, "Summary", str(source)]
                    environment = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}

                    result = subprocess.run(command, env=environment, text=True, capture_output=True)

                    self.assertEqual(result.returncode, 0, result.stderr)

                    if mode == "versions":
                        self.assertEqual(
                            summary.read_text(),
                            "## Summary\n\n"
                            "    PHP 8.5.12 (cli) (built: test)\n"
                            "    Symfony: v8.1.11\n"
                            "    Composer version 2.11.1\n"
                            "    phpunit/phpunit: 13.4.6\n\n\n",
                        )

                    for text in expected:
                        self.assertIn(text, summary.read_text())

                    for text in excluded:
                        self.assertNotIn(text, summary.read_text())

                    summary.write_text("")
                    result = subprocess.run(
                        command, env={**environment, "STATISTICS_COLLAPSED": "true"},
                        text=True, capture_output=True,
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(summary.read_text().startswith("<details>\n<summary>Summary</summary>\n\n"))
                    self.assertTrue(summary.read_text().endswith("\n</details>\n"))

                    for text in expected:
                        self.assertIn(text, summary.read_text())

                    summary.write_text("")
                    source.write_text(fixture.replace(next(line for line in fixture.splitlines()
                                                          if expected[-1] in line), ""))

                    result = subprocess.run(command, env=environment, text=True, capture_output=True)

                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Could not identify", result.stderr)
                    self.assertEqual(summary.read_text(), "")

    def test_core_job_overviews_report_actual_outcomes(self):
        self.assertIn("    env:\n      STATISTICS_COLLAPSED: 'true'\n", self.jobs["statistics"])

        for job, step, producer in (
            ("lightweight-analyzers", "PHPLoc", "phploc"),
            ("test", "PhpMetrics", "metrics"),
        ):
            content = self.jobs[job]

            match = re.search(rf"^      - name: Publish {step} statistics\n(.*?)(?=^      - |\Z)",
                              content, re.MULTILINE | re.DOTALL)

            assert match is not None

            self.assertIn("STATISTICS_COLLAPSED: 'true'", match[1])
            self.assertIn(f"STATISTICS_SOURCE_STATUS: ${{{{ steps.{producer}.outcome }}}}", match[1])

        self.assertNotIn("STATISTICS_COLLAPSED", self.jobs["static-analyzers"])

        jobs = {
            "lint-configuration": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "INFO": ("application-info", "Application information"),
                "COMPOSER": ("composer", "Composer validation"), "REQUIREMENTS": ("requirements", "Runtime requirements"),
                "YAML": ("yaml", "Symfony YAML"),
                "TOOLING": ("tooling", "Development tooling checks"),
                "PYRIGHT": ("pyright", "Pyright"),
                "COMPOSE": ("compose", "Compose and Dev Container"),
            },
            "lint-documentation": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "MARKDOWN": ("markdown", "Markdown lint"),
                "DOCUMENTATION": ("documentation", "Metadata and links"),
            },
            "lint-workflows": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "VALIDATION": ("validation", "Workflow and action validation"),
            },
            "security-check": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"),
                "SYMFONY_SECURITY": ("symfony-security", "Symfony security checker"),
                "DEPENDENCY_SECURITY": ("dependency-security", "Installed dependency audit"),
                "LOCKED_SECURITY": ("locked-security", "Application and tool lockfile audits"),
            },
            "gitleaks": {"SCAN": ("scan", "Gitleaks scan")},
            "docker-image-verify-pins": {"VERIFY": ("verify", "Multi-platform pin verification")},
            "docker-image-check-updates": {
                "AUTHENTICATION": ("authentication", "Docker Hub credential check"),
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "TESTS": ("tests", "Helper regression tests"),
                "UPDATES": ("updates", "Image version check"),
            },
            "statistics": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "VERSIONS": ("versions", "Tool versions"),
                "PROJECT": ("project", "Project files"),
                "PR_CHANGES": ("pr-changes", "PR changes"),
                "LICENSES": ("licenses", "Dependency licenses"),
                "PLATFORMS": ("platforms", "Docker builder platforms"),
            },
            "lightweight-analyzers": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "PHPCS": ("phpcs", "PHP CodeSniffer"),
                "ECS": ("ecs", "ECS"), "PHPLINT": ("phplint", "PHPLint"),
                "PARALLEL_LINT": ("parallel-lint", "PHP Parallel Lint"),
                "PHPLOC": ("phploc", "PHPLoc"), "ARTIFACT": ("artifact", "PHPLoc artifact"),
            },
            "static-analyzers": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "ANALYSIS": ("analyzer", "Analysis"),
                "ARTIFACT": ("artifact", "Psalm artifact"),
            },
            "test": {
                "BOOTSTRAP": ("bootstrap", "Bootstrap"), "CONFIGURE": ("configure", "CI configuration"),
                "INSTALL": ("install", "Dependency installation"), "PHPUNIT": ("phpunit", "PHPUnit"),
                "METRICS": ("metrics", "PhpMetrics report"), "VERIFY": ("verify-reports", "Report verification"),
                "SUMMARY": ("coverage-summary", "Test and coverage summary"),
                "CLOVER": ("clover", "Clover artifact"), "JUNIT": ("junit", "JUnit artifact"),
                "COVERAGE": ("coverage", "HTML coverage artifact"),
                "METRICS_ARTIFACT": ("metrics-artifact", "PhpMetrics artifact"),
            },
            "report": {
                "REPORTING": ("reporting", "Reporting selection"), "CLOVER": ("clover", "Clover download"),
                "JUNIT": ("junit", "JUnit download"), "BOOTSTRAP": ("bootstrap", "Bootstrap"),
                "INSTALL": ("install-coveralls", "Coveralls installation"),
                "COVERALLS": ("coveralls", "Coveralls upload"),
                "PREPARE": ("prepare-sonar", "Sonar report preparation"), "SONAR": ("sonar", "SonarQube scan"),
            },
            "docker-build": {
                "BUILDX": ("buildx", "Buildx setup"), "BUILD": ("build", "Image build"),
                "ARTIFACT": ("artifact", "Image artifact upload"),
            },
            "docker-scan": {
                "IMAGE": ("image", "Image artifact download"), "SCAN": ("scan", "Blocking Trivy scan"),
                "SARIF": ("sarif", "PR SARIF generation"), "UPLOAD": ("upload", "Code scanning upload"),
            },
        }

        for job, outcomes in jobs.items():
            job_names = (
                (f"{job}-development", f"{job}-production")
                if job in ("docker-build", "docker-scan") else (job,)
            )
            for job_name in job_names:
                self.check_core_job_overview(job, job_name, outcomes)

    def check_core_job_overview(self, job, job_name, outcomes):
        with self.subTest(job=job_name):
            with tempfile.TemporaryDirectory() as directory:
                content = self.expanded_jobs[job_name]
                matches = re.findall(
                    r"^      - name: Publish job overview\n(.*?)(?=^      - |\Z)",
                    content, re.MULTILINE | re.DOTALL,
                )

                self.assertEqual(len(matches), 1)

                step = matches[0]
                condition = "!cancelled()"

                if job == "report":
                    condition += (
                        " && (steps.checkout_primary.outcome == 'success' || "
                        "steps.checkout_retry.outcome == 'success')"
                        " && steps.reporting.outputs.enabled == 'true'"
                    )

                if job == "gitleaks":
                    condition += " && (job.status != 'success' || steps.scan.outcome != 'success')"

                    for cancelled in (False, True):
                        for status in ("success", "failure"):
                            for outcome in ("success", "failure", "skipped", ""):
                                expression = (
                                    condition.replace("!cancelled()", repr(not cancelled))
                                    .replace("job.status", repr(status))
                                    .replace("steps.scan.outcome", repr(outcome))
                                    .replace("&&", "and").replace("||", "or")
                                )

                                self.assertEqual(
                                    eval(expression, {"__builtins__": {}}),
                                    not cancelled and (status != "success" or outcome != "success"),
                                )

                self.assertIn(f"if: ${{{{ {condition} }}}}", step)
                self.assertIn("continue-on-error: true", step)
                self.assertIn("PRIOR_STATUS: ${{ job.status }}", step)
                title_match = re.search(
                    r"^          OVERVIEW_TITLE: (.+)$", step, re.MULTILINE,
                )

                assert title_match is not None

                title = title_match.group(1)

                self.assertIn("OVERVIEW_COLLAPSED: 'true'", step)

                for variable, (step_id, _) in outcomes.items():
                    self.assertIn(f"        id: {step_id}\n", content)
                    self.assertIn(f"{variable}: ${{{{ steps.{step_id}.outcome || 'skipped' }}}}", step)

                if job == "report":
                    self.assertIn("COVERALLS_TOKEN: ${{ steps.reporting.outputs.coveralls || 'unavailable' }}", step)
                    self.assertIn("SONAR_TOKEN_STATUS: ${{ steps.reporting.outputs.sonar || 'unavailable' }}", step)

                if job == "docker-scan":
                    self.assertIn(
                        "SARIF_ELIGIBILITY: ${{ github.event_name == 'pull_request' && "
                        "github.event.pull_request.head.repo.full_name == github.repository && "
                        "'eligible' || 'not eligible' }}", step,
                    )

                if job == "docker-image-check-updates":
                    condition = "(github.event_name == 'push' && github.ref == 'refs/heads/master') || github.event_name == 'schedule'"

                    self.assertIn(f"if: ${{{{ {condition} }}}}", content)
                    self.assertIn(f"AUTHENTICATION_ELIGIBLE: ${{{{ {condition} }}}}", step)

                    for event, ref, eligible in (
                        ("pull_request", "refs/pull/1/merge", False),
                        ("merge_group", "refs/heads/queue", False),
                        ("workflow_dispatch", "refs/heads/master", False),
                        ("push", "refs/heads/feature", False),
                        ("push", "refs/heads/master", True),
                        ("schedule", "refs/heads/master", True),
                    ):
                        expression = (
                            condition.replace("github.event_name", repr(event))
                            .replace("github.ref", repr(ref))
                            .replace("&&", "and").replace("||", "or")
                        )

                        self.assertEqual(eval(expression, {"__builtins__": {}}), eligible)

                command = re.search(r"^        run: (.+)$", step, re.MULTILINE)

                assert command is not None

                shell = command[1]
                variants = (
                    (job_name.rsplit("-", 1)[1],) if job in ("docker-build", "docker-scan")
                    else ("Psalm", "PHPStan", "PHP Insights") if job == "static-analyzers"
                    else ("",)
                )
                scenarios: list[tuple[str | None, str]] = [
                    (None, variant) for variant in variants
                ]

                scenarios.extend((failed, variants[0]) for failed in outcomes)

                if job == "gitleaks":
                    scenarios.append(("skipped", ""))

                for failed, variant in scenarios:
                    rendered_title = title.replace("${{ matrix.analyzer.name }}", variant)
                    values = dict.fromkeys(outcomes, "success" if failed is None else "skipped")

                    if failed is not None and failed != "skipped":
                        values[failed] = "failure"

                    summary = Path(directory) / "summary"

                    result = subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                        env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary),
                             "OVERVIEW_TITLE": rendered_title, "OVERVIEW_COLLAPSED": "true",
                             "EVENT_NAME": "pull_request",
                             "PRIOR_STATUS": "success" if failed is None else "failure",
                             "ANALYZER": variant if job == "static-analyzers" else "",
                             "TARGET": variant if job in (
                                 "docker-build", "docker-scan",
                             ) else "", "COVERALLS_TOKEN": "available",
                             "SONAR_TOKEN_STATUS": "not available",
                             "SARIF_ELIGIBILITY": "eligible", "AUTHENTICATION_ELIGIBLE": "true", **values},
                        capture_output=True, text=True, check=False,
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)

                    output = summary.read_text()

                    self.assertTrue(output.startswith("<details>\n" if failed is None else "<details open>\n"))
                    self.assertIn(f"<summary>{rendered_title}", output)
                    self.assertTrue(output.endswith("\n</details>\n"))
                    self.assertIn(f"Status at summary time: **{'Passed' if failed is None else 'Failed'}**", output)

                    for variable, (_, label) in outcomes.items():
                        expected = values[variable]

                        if job == "report" and variable in ("PREPARE", "SONAR") and expected == "skipped":
                            expected = "skipped (expected)"

                        self.assertIn(f"| {label} | {RESULT_LABELS[expected]} |", output)

                    if job in ("docker-build", "docker-scan"):
                        self.assertIn(f"Image: {variant}", output)

                    if job == "static-analyzers":
                        self.assertIn(f"| Analyzer | {variant} |", output)

                    if job == "report":
                        self.assertIn("| Coveralls token | Available |", output)
                        self.assertIn("| Sonar token | Not available |", output)

                    if job == "docker-scan":
                        self.assertIn("| PR SARIF eligibility (same-repository PRs only) | Eligible |", output)
                        self.assertIn("Failure can indicate findings or an error", output)
                        self.assertIn("SARIF generation does not imply upload success", output)

                    summary.unlink()

                if job in ("report", "docker-scan"):
                    cases = (
                        [
                            ({"COVERALLS_TOKEN": "not available", "SONAR_TOKEN_STATUS": "available",
                              "COVERALLS": "skipped", "SONAR": "success"},
                             ("| Coveralls token | Not available |", "| Sonar token | Available |",
                              "| Coveralls upload | Skipped (expected) |", "| SonarQube scan | Passed |")),
                            ({"COVERALLS_TOKEN": "available", "SONAR_TOKEN_STATUS": "available",
                              "COVERALLS": "failure", "SONAR": "success"},
                             ("| Coveralls upload | Failed |", "| SonarQube scan | Passed |")),
                        ] if job == "report" else [
                            ({"SARIF_ELIGIBILITY": "not eligible", "SARIF": "skipped", "UPLOAD": "skipped",
                              "SCAN": "success"},
                             ("| PR SARIF eligibility (same-repository PRs only) | Not eligible |",
                              "| PR SARIF generation | Skipped (expected) |", "| Blocking Trivy scan | Passed |")),
                            ({"SARIF_ELIGIBILITY": "eligible", "SARIF": "failure", "UPLOAD": "skipped",
                              "SCAN": "failure"},
                             ("| PR SARIF eligibility (same-repository PRs only) | Eligible |",
                              "| PR SARIF generation | Failed |", "| Blocking Trivy scan | Failed |")),
                        ]
                    )

                    for overrides, expected in cases:
                        environment = {
                            **os.environ, "GITHUB_STEP_SUMMARY": str(summary), "OVERVIEW_TITLE": title,
                            "OVERVIEW_COLLAPSED": "true", "EVENT_NAME": "pull_request",
                            "PRIOR_STATUS": "failure", "TARGET": "production",
                            "COVERALLS_TOKEN": "available", "SONAR_TOKEN_STATUS": "not available",
                            "SARIF_ELIGIBILITY": "eligible", **dict.fromkeys(outcomes, "success"), **overrides,
                        }
                        result = subprocess.run(
                            ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                            env=environment, capture_output=True, text=True, check=False,
                        )

                        self.assertEqual(result.returncode, 0, result.stderr)

                        for row in expected:
                            self.assertIn(row, summary.read_text())

                        summary.unlink()

                if job in ("static-analyzers", "report", "docker-scan", "docker-image-check-updates"):
                    status_scenarios = {
                        "docker-image-check-updates": [
                            ({"AUTHENTICATION_ELIGIBLE": "false", "AUTHENTICATION": "skipped"},
                             "✅", "Docker Hub credential check", "skipped (expected)"),
                            ({"AUTHENTICATION_ELIGIBLE": "true", "AUTHENTICATION": "skipped"},
                             "➖", "Docker Hub credential check", "skipped"),
                            ({"AUTHENTICATION_ELIGIBLE": "", "AUTHENTICATION": "skipped"},
                             "➖", "Docker Hub credential check", "skipped"),
                            ({"AUTHENTICATION_ELIGIBLE": "false", "AUTHENTICATION": "failure"},
                             "⚠️", "Docker Hub credential check", "failure"),
                            ({"AUTHENTICATION_ELIGIBLE": "false", "AUTHENTICATION": "skipped", "UPDATES": "failure"},
                             "⚠️", "Image version check", "failure"),
                            ({"AUTHENTICATION_ELIGIBLE": "true", "AUTHENTICATION": "success"},
                             "✅", "Docker Hub credential check", "success"),
                        ],
                        "static-analyzers": [
                            ({"ANALYZER": "PHPStan", "ARTIFACT": "skipped"}, "✅", "Psalm artifact", "skipped (expected)"),
                            ({"ANALYZER": "PHP Insights", "ARTIFACT": "skipped"}, "✅", "Psalm artifact", "skipped (expected)"),
                            ({"ANALYZER": "Psalm", "ARTIFACT": "skipped"}, "➖", "Psalm artifact", "skipped"),
                            ({"ANALYZER": "unknown", "ARTIFACT": "skipped"}, "⚠️", "Psalm artifact", "skipped"),
                            ({"ANALYZER": "PHPStan", "ARTIFACT": "failure"}, "⚠️", "Psalm artifact", "failure"),
                        ],
                        "report": [
                            ({"SONAR_TOKEN_STATUS": "not available", "PREPARE": "skipped", "SONAR": "skipped"},
                             "✅", "SonarQube scan", "skipped (expected)"),
                            ({"COVERALLS_TOKEN": "not available", "SONAR_TOKEN_STATUS": "available",
                              "INSTALL": "skipped", "COVERALLS": "skipped"},
                             "✅", "Coveralls upload", "skipped (expected)"),
                            ({"COVERALLS_TOKEN": "available", "INSTALL": "skipped"},
                             "➖", "Coveralls installation", "skipped"),
                            ({"SONAR_TOKEN_STATUS": "available", "SONAR": "skipped"},
                             "➖", "SonarQube scan", "skipped"),
                            ({"COVERALLS_TOKEN": "unavailable", "COVERALLS": "skipped"},
                             "⚠️", "Coveralls upload", "skipped"),
                            ({"SONAR_TOKEN_STATUS": "not available", "SONAR": "failure"},
                             "⚠️", "SonarQube scan", "failure"),
                        ],
                        "docker-scan": [
                            ({"SARIF_ELIGIBILITY": "not eligible", "SARIF": "skipped", "UPLOAD": "skipped"},
                             "✅", "PR SARIF generation", "skipped (expected)"),
                            ({"SARIF_ELIGIBILITY": "eligible", "SARIF": "skipped"},
                             "➖", "PR SARIF generation", "skipped"),
                            ({"SARIF_ELIGIBILITY": "eligible", "UPLOAD": "skipped"},
                             "➖", "Code scanning upload", "skipped"),
                            ({"SARIF_ELIGIBILITY": "unknown", "SARIF": "skipped"},
                             "⚠️", "PR SARIF generation", "skipped"),
                            ({"SARIF_ELIGIBILITY": "not eligible", "UPLOAD": "failure"},
                             "⚠️", "Code scanning upload", "failure"),
                            ({"SARIF_ELIGIBILITY": "not eligible", "SARIF": "skipped", "UPLOAD": "skipped",
                              "SCAN": "failure"},
                             "⚠️", "Blocking Trivy scan", "failure"),
                        ],
                    }

                    for overrides, icon, label, expected in status_scenarios[job]:
                        with self.subTest(job=job, overrides=overrides):
                            environment = {
                                **os.environ, "GITHUB_STEP_SUMMARY": str(summary), "OVERVIEW_TITLE": title,
                                "OVERVIEW_COLLAPSED": "true", "EVENT_NAME": "pull_request",
                                "PRIOR_STATUS": "success", "TARGET": "production", "ANALYZER": "Psalm",
                                "COVERALLS_TOKEN": "available", "SONAR_TOKEN_STATUS": "available",
                                "SARIF_ELIGIBILITY": "eligible", "AUTHENTICATION_ELIGIBLE": "true",
                                **dict.fromkeys(outcomes, "success"), **overrides,
                            }

                            result = subprocess.run(
                                ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                                env=environment, capture_output=True, text=True, check=False,
                            )

                            self.assertEqual(result.returncode, 0, result.stderr)
                            output = summary.read_text()

                            self.assertIn(f" · {icon} ", output)
                            self.assertIn(f"| {label} | {RESULT_LABELS[expected]} |", output)

                            if job == "docker-image-check-updates":
                                self.assertIn("Version updates are advisory", output)

                            summary.unlink()

                if job == "statistics":
                    result = subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                        env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary),
                             "OVERVIEW_TITLE": title, "OVERVIEW_COLLAPSED": "true",
                             "EVENT_NAME": "push", "PRIOR_STATUS": "success",
                             **dict.fromkeys(outcomes, "success"), "LICENSES": "failure"},
                        capture_output=True, text=True, check=False,
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(summary.read_text().startswith("<details open>\n"))
                    self.assertIn("⚠️ Results need attention", summary.read_text())
                    self.assertIn("Status at summary time: **Passed**", summary.read_text())
                    self.assertIn("| Dependency licenses | Failed |", summary.read_text())
                    summary.unlink()

    def test_standalone_workflow_overviews_report_actual_step_outcomes(self):
        titles = {
            "dependency-review.yml": "Dependency review",
            "codeql.yml": "CodeQL workflow analysis",
            "scorecard.yml": "OpenSSF Scorecard analysis",
            "vulnerability-scan.yml": "Docker image vulnerability scan",
            "docker-image-updates.yml": "Docker image pin maintenance",
            "action-updates.yml": "Action and workflow tool updates",
        }
        workflows = {
            "dependency-review.yml": {"REVIEW": ("review", "Dependency review")},
            "codeql.yml": {
                "INITIALIZE": ("initialize", "CodeQL initialization"),
                "ANALYZE": ("analyze", "Workflow analysis and upload"),
            },
            "scorecard.yml": {
                "ANALYSIS": ("analysis", "Scorecard analysis"),
                "ARTIFACT": ("artifact", "SARIF artifact upload"),
                "UPLOAD": ("upload", "Code scanning upload"),
            },
            "vulnerability-scan.yml": {
                "BUILD": ("build", "Image build"), "SARIF": ("sarif", "Trivy SARIF report"),
                "UPLOAD": ("upload", "Code scanning upload"), "SCAN": ("scan", "Blocking Trivy scan"),
            },
            "docker-image-updates.yml": {
                "BOOTSTRAP": ("bootstrap", "Maintenance container"),
                "TESTS": ("tests", "Helper regression tests"), "UPDATE": ("update", "Image pin updates"),
                "VERIFY": ("verify", "Pin verification"),
                "COMPOSER": ("composer", "Composer synchronization"),
                "DOCTRINE": ("doctrine", "Doctrine synchronization"),
                "CI_MARIADB": ("ci-mariadb", "CI MariaDB synchronization"),
                "DETAILS": ("details", "Change report preparation"),
                "PULL_REQUEST": ("pull-request", "Pull request action"),
            },
            "action-updates.yml": {
                "UPDATES": ("updates", "Action and workflow tool update check"),
            },
        }

        for filename, outcomes in workflows.items():
            with self.subTest(workflow=filename), tempfile.TemporaryDirectory() as directory:
                content = (WORKFLOWS / filename).read_text()
                match = re.search(
                    r"^      - name: Publish workflow run overview\n"
                    r"(.*?)(?=^      - |\Z)", content, re.MULTILINE | re.DOTALL,
                )

                assert match is not None
                step = match.group(1)
                if filename == "dependency-review.yml":
                    self.assertIn(
                        "if: ${{ !cancelled() && (github.event_name != 'pull_request' || "
                        "!github.event.pull_request.draft) }}", step,
                    )
                else:
                    self.assertIn("if: ${{ !cancelled() }}", step)
                self.assertIn("continue-on-error: true", step)
                self.assertIn("PRIOR_STATUS: ${{ job.status }}", step)
                self.assertIn(f"OVERVIEW_TITLE: {titles[filename]}", step)

                for variable, (step_id, _) in outcomes.items():
                    self.assertIn(f"        id: {step_id}\n", content)
                    self.assertIn(
                        f"{variable}: ${{{{ steps.{step_id}.outcome || 'skipped' }}}}", step,
                    )

                if filename == "docker-image-updates.yml":
                    self.assertIn("run: bash scripts/docker/image-update-overview.sh", step)
                    shell = "bash scripts/docker/image-update-overview.sh"
                    helper = (WORKFLOW.parents[2] / "scripts/docker/image-update-overview.sh").read_text()

                    self.assertIn("bash scripts/ci/ci-workflow-overview.sh", helper)
                else:
                    command = re.search(r"^        run: (.+)$", step, re.MULTILINE)

                    assert command is not None
                    shell = command[1]
                    self.assertIn("bash scripts/ci/standalone-workflow-steps.sh", shell)

                summary = Path(directory) / "summary"

                (Path(directory) / "docker-image-changes.md").write_text("## Proposed changes\n")

                extra = dict(
                    RUNNER_TEMP=directory, BASE_BRANCH="master", PR_URL="", PR_OPERATION="",
                    PHP_READINESS_SUMMARY="", PHP_READINESS_RESULT="failure",
                    UPDATE_RESULT="unavailable",
                )

                scenarios = [("success", None, "")] + [
                    ("failure", variable, "") for variable in outcomes
                ]

                if filename == "vulnerability-scan.yml":
                    scenarios = [(status, failed, "production") for status, failed, _ in scenarios]

                    scenarios.append(("success", None, "development"))

                for status, failed, target in scenarios:
                    values = {
                        variable: "skipped" if status == "failure" else "success"
                        for variable in outcomes
                    }

                    if failed is not None:
                        values[failed] = status

                    result = subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", shell],
                        env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary),
                             "EVENT_NAME": "workflow_dispatch", "PRIOR_STATUS": status,
                             "OVERVIEW_TITLE": titles[filename],
                             "TARGET": target,
                             **extra, **values},
                        cwd=WORKFLOW.parents[2],
                        capture_output=True, text=True, check=False,
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)

                    output = summary.read_text()
                    heading = f"## {titles[filename]}"

                    if filename == "vulnerability-scan.yml":
                        heading += f" · {target}"

                    self.assertIn(f"{heading}\n", output)
                    self.assertIn(f"Status at summary time: **{RESULT_LABELS[status]}**", output)

                    for variable, (_, label) in outcomes.items():
                        self.assertIn(f"| {label} | {RESULT_LABELS[values[variable]]} |", output)

                    if filename == "vulnerability-scan.yml":
                        self.assertIn(f"Image: {target}", output)
                        self.assertIn("Failure can indicate findings or an error", output)
                        self.assertIn("SARIF generation does not imply upload success", output)
                    else:
                        self.assertNotIn("Image:", output)

                    if filename == "docker-image-updates.yml":
                        self.assertIn("> [!WARNING]", output)
                        self.assertIn("**Result: Unavailable**", output)
                        self.assertIn("readiness job: failure", output)

                    summary.unlink()

                unavailable = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", shell], cwd=directory,
                    env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary),
                         "EVENT_NAME": "push", "PRIOR_STATUS": "failure",
                         "TARGET": "", **extra, **dict.fromkeys(outcomes, "skipped")},
                    text=True, capture_output=True, check=False,
                )

                self.assertNotEqual(unavailable.returncode, 0)

                missing = (
                    "image-update-overview.sh" if filename == "docker-image-updates.yml"
                    else "standalone-workflow-steps.sh"
                )

                self.assertIn(missing, unavailable.stderr)

    def test_overview_uses_readable_results_and_shows_failures_first(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-workflow-overview.sh"
        result = subprocess.run(
            ["bash", str(helper), "Open the failed step log.", "Bootstrap", "success",
             "Analysis", "failure", "Artifact", "skipped (expected)"],
            env={**os.environ, "EVENT_NAME": "pull_request", "PRIOR_STATUS": "success",
                 "OVERVIEW_COLLAPSED": "true", "OVERVIEW_TITLE": "Analysis", "TARGET": ""},
            text=True, capture_output=True, check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Event: Pull request", result.stdout)
        self.assertIn("Status at summary time: **Passed**", result.stdout)
        self.assertIn("| Analysis | Failed |", result.stdout)
        self.assertIn("| Artifact | Skipped (expected) |", result.stdout)
        self.assertLess(result.stdout.index("| Analysis |"), result.stdout.index("| Bootstrap |"))
        self.assertTrue(result.stdout.startswith("<details open>"))
        self.assertNotIn("before overview", result.stdout)

    def test_gate_logs_explain_skips_without_requiring_a_summary_file(self):
        environment = {
            "EVENT_NAME": "pull_request", "REF": "refs/heads/master", "GITHUB_STEP_SUMMARY": "",
            "CHANGES": "success", "CI_SUMMARY": "success", "GITLEAKS": "success",
            "DOCUMENTATION_CHANGED": "true", "LINT_DOCUMENTATION": "success",
            **dict.fromkeys(("CONFIGURATION_CHANGED", "WORKFLOWS_CHANGED", "SECURITY_CHANGED",
                             "IMAGES_CHANGED", "PHP_CHANGED", "TESTS_CHANGED", "DOCKER_CHANGED"), "false"),
            **dict.fromkeys(("SECURITY_CHECK", "DOCKER_UPDATES", "DOCKER_PINS", "LINT_CONFIGURATION",
                             "LINT_WORKFLOWS", "STATIC_ANALYZERS", "LIGHTWEIGHT_ANALYZERS", "TEST", "REPORT",
                             "DOCKER_BUILD_DEVELOPMENT", "DOCKER_BUILD_PRODUCTION",
                             "DOCKER_SCAN_DEVELOPMENT", "DOCKER_SCAN_PRODUCTION"), "skipped"),
        }

        for job in ("ci-summary", "ci-result"):
            with self.subTest(job=job):
                result = self.run_gate(job, environment)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Event: Pull request", result.stdout)
                self.assertIn("Skipped      Static analyzer matrix", result.stdout)
                self.assertIn("Changed files do not affect PHP validation inputs.", result.stdout)
                self.assertNotIn("result: skipped", result.stdout)
                self.assertNotIn("::error::", result.stderr)

        failed = self.run_gate("ci-result", {**environment, "PHP_CHANGED": "true",
                                           "STATIC_ANALYZERS": "failure"})

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Failed       Static analyzer matrix", failed.stdout)
        self.assertIn("Open the named job logs", failed.stdout)
        self.assertIn("::error::Static analyzer matrix: expected result 'success', got 'failure'.", failed.stderr)
        self.assertNotIn("[PASS]", failed.stdout)

    def test_draft_guard_explains_the_block_in_logs_and_summary(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-block-draft.sh"

        for mode in ("ci", "dependency-review"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                summary = Path(directory) / "summary"
                result = subprocess.run(
                    ["bash", str(helper), mode],
                    env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 1)
                self.assertIn("Next step:", result.stdout)
                self.assertIn("Ready for review", result.stdout)
                self.assertIn("::error::Draft pull requests require", result.stdout)
                self.assertTrue(summary.is_file())
                self.assertIn("intentionally failing", summary.read_text())
                self.assertIn("parent pull requests", summary.read_text())

        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                ["bash", str(helper), "ci"],
                env={**os.environ, "GITHUB_STEP_SUMMARY": directory},
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 1)
            self.assertIn("::warning::Could not write the draft validation summary.", result.stdout)
            self.assertIn("::error::Draft pull requests require", result.stdout)

    def test_overview_helper_renders_complete_status_and_target_formats(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-workflow-overview.sh"
        cases = (
            ("false", "success", "", "success", "success", "✅ Reported checks match expectations"),
            ("false", "failure", "production", "success", "skipped", "⚠️ Results need attention"),
            ("true", "success", "development", "success", "skipped", "➖ Some checks did not run"),
            ("true", "success", "", "failure", "skipped", "⚠️ Results need attention"),
            ("true", "success", "", "unavailable", "success", "⚠️ Results need attention"),
            ("true", "success", "", "success", "success", "✅ Reported checks match expectations"),
            ("true", "failure", "", "failure", "skipped", "⚠️ Results need attention"),
            ("true", "cancelled", "", "cancelled", "skipped", "⚠️ Results need attention"),
        )

        for collapsed, status, target, scan, upload, overview in cases:
            with self.subTest(collapsed=collapsed, status=status, target=target, scan=scan, upload=upload):
                result = subprocess.run(
                    ["bash", str(helper), "See logs.", "Scan", scan, "Upload", upload],
                    env={**os.environ, "EVENT_NAME": "pull_request", "PRIOR_STATUS": status,
                         "OVERVIEW_TITLE": "Example", "OVERVIEW_COLLAPSED": collapsed, "TARGET": target},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                target_text = f" · Image: {target}" if target else ""
                heading_target = f" · {target}" if target else ""

                if collapsed == "true":
                    details = "<details open>" if "⚠️" in overview else "<details>"
                    heading = f"{details}\n<summary>Example{heading_target} · {overview}</summary>\n"
                    closing = "\n</details>\n"
                else:
                    heading = f"## Example{heading_target}\n\n{overview}\n"
                    closing = ""

                self.assertEqual(
                    result.stdout,
                    f"{heading}\nEvent: Pull request{target_text} · Status at summary time: **{RESULT_LABELS[status]}**\n\n"
                    f"| Check | Result |\n| --- | --- |\n| Scan | {RESULT_LABELS[scan]} |\n"
                    f"| Upload | {RESULT_LABELS[upload]} |\n\n"
                    f"See logs.\n{closing}",
                )

        for label, finding, expected in (
            ("Update finding", "current", "✅ Reported checks match expectations"),
            ("Update finding", "updates available", "⚠️ Results need attention"),
            ("Update finding", "success", "⚠️ Results need attention"),
            ("Update finding", "unavailable", "⚠️ Results need attention"),
            ("Analyzer", "PHPStan", "✅ Reported checks match expectations"),
            ("Analyzer", "", "⚠️ Results need attention"),
            ("Sonar token", "not available", "✅ Reported checks match expectations"),
            ("Sonar token", "eligible", "⚠️ Results need attention"),
            ("PR SARIF eligibility (same-repository PRs only)", "available",
             "⚠️ Results need attention"),
            ("Optional check", "skipped (expected)", "✅ Reported checks match expectations"),
        ):
            with self.subTest(label=label, finding=finding):
                result = subprocess.run(
                    ["bash", str(helper), "See logs.", "Update check", "success", label, finding],
                    env={**os.environ, "EVENT_NAME": "schedule", "PRIOR_STATUS": "success",
                         "OVERVIEW_COLLAPSED": "true", "TARGET": ""},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)
                self.assertEqual(result.stdout.startswith("<details open>"), "⚠️" in expected)

    def test_image_update_overview_references_readiness_only_when_published(self):
        workflow = (WORKFLOWS / "docker-image-updates.yml").read_text()
        match = re.search(
            r"^      - name: Publish workflow run overview\n"
            r"(.*?)(?=^      - |\Z)", workflow, re.MULTILINE | re.DOTALL,
        )

        assert match is not None
        step = match.group(1)

        self.assertIn("PHP_READINESS_SUMMARY: ${{ needs.php-minor-readiness.outputs.summary-outcome }}", step)
        self.assertIn("PHP_READINESS_RESULT: ${{ needs.php-minor-readiness.result }}", step)
        self.assertIn("run: bash scripts/docker/image-update-overview.sh", step)
        shell = "bash scripts/docker/image-update-overview.sh"

        for publication, job_result in (("success", "success"), ("success", "failure"),
                                        ("failure", "failure"), ("", "skipped")):
            with self.subTest(publication=publication, job_result=job_result), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                summary = root / "summary"

                (root / "docker-image-changes.md").write_text("## Change report\n")

                outcomes = dict.fromkeys(
                    ("BOOTSTRAP", "TESTS", "UPDATE", "VERIFY", "COMPOSER", "DOCTRINE",
                     "CI_MARIADB", "DETAILS", "PULL_REQUEST"), "success",
                )

                result = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                    env={**os.environ, **outcomes, "GITHUB_STEP_SUMMARY": str(summary),
                         "EVENT_NAME": "schedule", "PRIOR_STATUS": "success",
                         "OVERVIEW_TITLE": "Docker image pin maintenance", "TARGET": "",
                         "RUNNER_TEMP": directory, "BASE_BRANCH": "master",
                         "PR_URL": "", "PR_OPERATION": "", "PHP_READINESS_SUMMARY": publication,
                         "PHP_READINESS_RESULT": job_result},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                output = summary.read_text()

                self.assertIn("## Docker image pin maintenance\n", output)
                self.assertIn("## Change report\n", output)

                if publication == "success":
                    self.assertIn("PHP minor readiness evidence is in the **Check PHP minor upgrade readiness** job summary", output)
                    self.assertIn(f"(job result: {job_result})", output)
                    self.assertNotIn("## PHP minor upgrade readiness", output)
                    self.assertNotIn("**Result: Unavailable**", output)
                else:
                    self.assertEqual(output.count("## PHP minor upgrade readiness"), 1)
                    self.assertIn("**Result: Unavailable**", output)
                    self.assertIn(f"summary step: {publication or 'unavailable'}; readiness job: {job_result}", output)
                    self.assertIn("No compatibility conclusion can be drawn", output)

    def test_overview_helper_rejects_invalid_inputs_and_write_errors(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/ci-workflow-overview.sh"
        environment = {**os.environ, "EVENT_NAME": "push", "PRIOR_STATUS": "success", "TARGET": ""}

        for arguments in ([], ["footer"], ["footer", "check"], ["footer", "check", "success", "extra"]):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    ["bash", str(helper), *arguments], env=environment,
                    text=True, capture_output=True, check=False,
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Usage:", result.stderr)

        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                ["bash", "-c", 'bash "$1" footer check success > "$2"', "_", str(helper), directory],
                env=environment, text=True, capture_output=True, check=False,
            )

            self.assertNotEqual(result.returncode, 0)

    def test_scheduled_image_enforcement_is_independent_of_reporting(self):
        workflow = (WORKFLOWS / "vulnerability-scan.yml").read_text()
        steps = dict(re.findall(
            r"^      - name: ([^\n]+)\n(.*?)(?=^      - |\Z)",
            workflow, re.MULTILINE | re.DOTALL,
        ))
        build = steps["Build the Docker image"]
        sarif = steps["Create Trivy SARIF report"]
        upload = steps["Upload Trivy SARIF report"]
        scan = steps["Scan image with Trivy"]

        self.assertIn("        id: build\n", build)
        self.assertIn("        id: sarif\n", sarif)
        self.assertIn("        id: upload\n", upload)
        self.assertIn("        id: scan\n", scan)
        self.assertLess(workflow.index("name: Upload Trivy SARIF report"),
                        workflow.index("name: Scan image with Trivy"))
        condition = re.search(r"^        if: \$\{\{ (.+) \}\}$", scan, re.MULTILINE)

        assert condition is not None

        self.assertEqual(condition.group(1),
                         "!cancelled() && steps.build.outcome == 'success'")

        for build_result in ("success", "failure", "skipped"):
            for sarif_result in ("success", "failure", "skipped"):
                for upload_result in ("success", "failure", "skipped"):
                    for cancelled in (False, True):
                        with self.subTest(build=build_result, sarif=sarif_result,
                                          upload=upload_result, cancelled=cancelled):
                            expression = condition.group(1).replace(
                                "!cancelled()", repr(not cancelled),
                            ).replace("steps.build.outcome", repr(build_result)).replace(
                                "&&", "and",
                            )

                            result = eval(expression, {"__builtins__": {}})

                            self.assertEqual(result, not cancelled and build_result == "success")

        for step in (sarif, upload, scan):
            self.assertNotIn("continue-on-error", step)

        self.assertIn("exit-code: '1'", scan)

    def test_action_update_workflow_preserves_checker_outcomes(self):
        workflow = (WORKFLOWS / "action-updates.yml").read_text()

        self.assertIn("  schedule:\n", workflow)
        self.assertIn("    - cron: '17 6 * * *'\n", workflow)
        self.assertIn("  workflow_dispatch:\n", workflow)
        self.assertIn("permissions:\n  contents: read\n", workflow)
        self.assertIn("          persist-credentials: false\n", workflow)
        self.assertIn("          install-dependencies: 'false'\n", workflow)
        self.assertIn("          print-versions: 'false'\n", workflow)
        self.assertIn("        if: ${{ failure() }}\n", workflow)
        self.assertIn("        if: ${{ always() }}\n", workflow)
        match = re.search(
            r"^      - name: Check Action and workflow tool updates\n"
            r"(.*?)(?=^      - |\Z)",
            workflow, re.MULTILINE | re.DOTALL,
        )

        assert match is not None
        step = match.group(1)

        self.assertIn("id: updates", step)
        self.assertIn("run: bash scripts/ci/ci-action-update-status.sh", step)
        self.assertNotIn("continue-on-error:", step)
        shell = "bash scripts/ci/ci-action-update-status.sh"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            (root / "scripts/ci").mkdir(parents=True)
            shutil.copyfile(
                WORKFLOW.parents[2] / "scripts/ci/ci-action-update-status.sh",
                root / "scripts/ci/ci-action-update-status.sh",
            )
            docker = root / "docker"

            docker.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$*" > "$DOCKER_ARGS"\nexit "$CHECKER_STATUS"\n'
            )
            docker.chmod(0o755)

            for status, expected, message in (
                (0, 0, "current"),
                (1, 0, "updates available"),
                (2, 2, "incomplete"),
                (17, 17, "incomplete"),
                (127, 127, "incomplete"),
            ):
                with self.subTest(checker_status=status):
                    output = root / "output"
                    args = root / "args"

                    result = subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", shell], cwd=root,
                        env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}",
                             "DOCKER_ARGS": str(args), "CHECKER_STATUS": str(status),
                             "GITHUB_OUTPUT": str(output)},
                        text=True, capture_output=True, check=False,
                    )

                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertEqual(output.read_text(), f"result={message}\n")
                    self.assertEqual(
                        args.read_text().strip(),
                        "compose -f compose.yaml -f docker/ci-compose.yaml exec -T "
                        "-e ACTION_UPDATE_PLAN=build/action-updates/plan php "
                        "bash scripts/checks/check-action-updates.sh",
                    )

                    if status > 1:
                        self.assertIn(f"::error::Action and workflow tool update checks failed "
                                      f"(exit {status}).", result.stdout)
                    else:
                        self.assertNotIn("::error::", result.stdout)

                    output.unlink()

            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", shell], cwd=root,
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}",
                     "DOCKER_ARGS": str(root / "args"), "CHECKER_STATUS": "0",
                     "GITHUB_OUTPUT": str(root)},
                text=True, capture_output=True, check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(result.stderr)

            docker.unlink()
            (root / "bash").symlink_to("/bin/bash")
            (root / "mkdir").symlink_to("/bin/mkdir")
            (root / "rm").symlink_to("/bin/rm")

            result = subprocess.run(
                ["/bin/bash", "-euo", "pipefail", "-c", shell], cwd=root,
                env={**os.environ, "PATH": str(root), "GITHUB_OUTPUT": str(root / "output")},
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 127)
            self.assertEqual((root / "output").read_text(), "result=incomplete\n")
            self.assertIn("exit 127", result.stdout)
            self.assertIn("docker", result.stderr)

    def test_action_update_overview_displays_finding_and_step_outcome(self):
        workflow = (WORKFLOWS / "action-updates.yml").read_text()
        match = re.search(
            r"^      - name: Publish workflow run overview\n"
            r"(.*?)(?=^      - |\Z)", workflow, re.MULTILINE | re.DOTALL,
        )

        assert match is not None
        step = match.group(1)

        self.assertIn("UPDATE_RESULT: ${{ steps.updates.outputs.result || 'unavailable' }}", step)
        command = re.search(r"^        run: (.+)$", step, re.MULTILINE)

        assert command is not None
        shell = command[1]

        for outcome, finding in (
            ("success", "current"), ("success", "updates available"),
            ("failure", "incomplete"), ("failure", "unavailable"),
            ("skipped", "unavailable"),
        ):
            with self.subTest(outcome=outcome, finding=finding), tempfile.TemporaryDirectory() as directory:
                summary = Path(directory) / "summary"
                result = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", shell], cwd=WORKFLOW.parents[2],
                    env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary), "EVENT_NAME": "schedule",
                         "PRIOR_STATUS": "success" if outcome == "success" else "failure",
                         "UPDATES": outcome, "UPDATE_RESULT": finding},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"| Action and workflow tool update check | {RESULT_LABELS[outcome]} |", summary.read_text())
                self.assertIn(f"| Update finding | {RESULT_LABELS[finding]} |", summary.read_text())

    def test_action_update_publication_guards(self):
        workflow = yaml.safe_load((WORKFLOWS / "action-updates.yml").read_text())
        steps = {step["name"]: step for step in workflow["jobs"]["check"]["steps"]}
        token = steps["Create repository-scoped GitHub App token"]
        pull_request = steps["Create or update Action pull request"]

        self.assertEqual(token["with"]["permission-workflows"], "write")
        self.assertIn("steps.details.outputs.has_updates == 'true'", pull_request["if"])
        self.assertEqual(
            pull_request["with"]["add-paths"], "${{ steps.details.outputs.add_paths }}",
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workflow_file = root / ".github/workflows/check.yml"
            report = root / "build/action-updates"

            workflow_file.parent.mkdir(parents=True)
            report.mkdir(parents=True)
            (root / ".gitignore").write_text("build/\n")
            workflow_file.write_text("original\n")

            def git(*args):
                return subprocess.run(
                    ["git", *args], cwd=root, text=True, capture_output=True,
                    check=True, env={**os.environ, "GIT_AUTHOR_NAME": "Test",
                                     "GIT_AUTHOR_EMAIL": "test@example.invalid",
                                     "GIT_COMMITTER_NAME": "Test",
                                     "GIT_COMMITTER_EMAIL": "test@example.invalid"},
                ).stdout.strip()

            git("init", "-b", "master")
            git("add", ".")
            git("commit", "-m", "fixture")
            git("remote", "add", "origin", str(root))
            sha = git("rev-parse", "HEAD")
            output = root / "output"
            helper = WORKFLOW.parents[2] / "scripts/ci/action-update-pr.sh"
            env = {**os.environ, "PATH": os.defpath, "SOURCE_SHA": sha,
                   "BASE_BRANCH": "master", "GITHUB_OUTPUT": str(output)}

            initial = subprocess.run(
                ["bash", str(helper), "check-source"], cwd=root, env=env,
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(initial.returncode, 0, initial.stderr)
            unchanged = subprocess.run(
                ["bash", str(helper), "verify"], cwd=root, env=env,
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(unchanged.returncode, 0, unchanged.stderr)
            self.assertIn("has_updates=false", output.read_text())
            output.unlink()
            workflow_file.write_text("updated\n")
            (report / "prepared-allowed").write_bytes(b".github/workflows/check.yml\0")
            result = subprocess.run(
                ["bash", str(helper), "verify"], cwd=root, env=env,
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("has_updates=true", output.read_text())
            pathspecs = output.read_text().split(
                "add_paths<<ACTION_UPDATE_PATHS\n", 1,
            )[1].split("\nACTION_UPDATE_PATHS", 1)[0].splitlines()

            self.assertEqual(pathspecs, [":(literal).github/workflows/check.yml"])
            git("add", "--", *pathspecs)
            self.assertEqual(
                git("diff", "--cached", "--name-only"),
                ".github/workflows/check.yml",
            )
            git("restore", "--staged", ".")
            output.unlink()
            metadata = root / ".github/actions/nested/[check]/action.yaml"
            metadata.parent.mkdir(parents=True)
            metadata.write_text("original\n")
            git("add", "--", ":(literal).github/actions/nested/[check]/action.yaml")
            git("commit", "-m", "metadata fixture")
            env["SOURCE_SHA"] = git("rev-parse", "HEAD")
            metadata.write_text("updated\n")
            (report / "prepared-allowed").write_bytes(
                b".github/workflows/check.yml\0.github/actions/nested/[check]/action.yaml\0"
            )
            mixed = subprocess.run(
                ["bash", str(helper), "verify"], cwd=root, env=env,
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(mixed.returncode, 0, mixed.stderr)
            pathspecs = output.read_text().split(
                "add_paths<<ACTION_UPDATE_PATHS\n", 1,
            )[1].split("\nACTION_UPDATE_PATHS", 1)[0].splitlines()
            git("add", "--", *pathspecs)
            self.assertEqual(
                git("diff", "--cached", "--name-only").splitlines(),
                [".github/actions/nested/[check]/action.yaml",
                 ".github/workflows/check.yml"],
            )
            git("restore", "--staged", ".")
            output.unlink()

            for name, diagnostic in (
                ("comma,name.yml", "cannot be represented in the publication input"),
                ("newline\nname.yml", "cannot be represented in the publication input"),
                ("check.lock.yml", "Generated Action pins require compiler regeneration"),
                ("check.lock.yaml", "Generated Action pins require compiler regeneration"),
            ):
                unsupported = workflow_file.parent / name
                unsupported.write_text("original\n")
                git("add", "--", f":(literal).github/workflows/{name}")
                git("commit", "-m", "unsupported path fixture")
                env["SOURCE_SHA"] = git("rev-parse", "HEAD")
                unsupported.write_text("updated\n")
                (report / "prepared-allowed").write_bytes(
                    b".github/workflows/check.yml\0.github/actions/nested/[check]/action.yaml\0"
                    + f".github/workflows/{name}".encode() + b"\0"
                )
                rejected_path = subprocess.run(
                    ["bash", str(helper), "verify"], cwd=root, env=env,
                    text=True, capture_output=True, check=False,
                )

                self.assertNotEqual(rejected_path.returncode, 0)
                self.assertIn(
                    diagnostic,
                    rejected_path.stderr,
                )
                self.assertFalse(output.exists())
                unsupported.write_text("original\n")

            (root / "unexpected.txt").write_text("unexpected\n")
            rejected = subprocess.run(
                ["bash", str(helper), "verify"], cwd=root, env=env,
                text=True, capture_output=True, check=False,
            )

            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("Unexpected Action update path", rejected.stderr)
            self.assertFalse(output.exists())
            (root / "unexpected.txt").unlink()
            missing = subprocess.run(
                ["bash", str(helper), "verify"], cwd=root,
                env={**env, "BASE_BRANCH": "missing"}, text=True,
                capture_output=True, check=False,
            )

            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("Cannot verify the remote base branch", missing.stderr)
            self.assertFalse(output.exists())

    def test_action_update_guard_allows_only_verified_agentic_pairs(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/action-update-pr.sh"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".github/workflows/check.md"
            lock = source.with_suffix(".lock.yml")
            unplanned = source.with_name("unplanned.yml")
            report = root / "build/action-updates"
            source.parent.mkdir(parents=True)
            report.mkdir(parents=True)
            (root / ".gitignore").write_text("build/\noutput\n")
            source.write_text("before\n")
            lock.write_text("before\n")
            unplanned.write_text("before\n")
            subprocess.run(["git", "init", "-qb", "master"], cwd=root, check=True)
            subprocess.run(["git", "add", ".gitignore", ".github"], cwd=root, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture"], cwd=root, check=True,
            )
            subprocess.run(["git", "remote", "add", "origin", str(root)], cwd=root, check=True)
            sha = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True, capture_output=True, check=True,
            ).stdout.strip()
            source.write_text("after\n")
            lock.write_text("after\n")
            allowed = report / "agentic-allowed"
            allowed.write_bytes(b".github/workflows/check.md\0.github/workflows/check.lock.yml\0")
            (report / "prepared-allowed").write_bytes(b".github/workflows/check.md\0")
            env = {**os.environ, "PATH": os.defpath, "SOURCE_SHA": sha, "BASE_BRANCH": "master",
                   "GITHUB_OUTPUT": str(root / "output")}

            def verify():
                return subprocess.run(
                    ["bash", str(helper), "verify"], cwd=root, env=env,
                    text=True, capture_output=True, check=False,
                )

            accepted = verify()
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertIn(":(literal).github/workflows/check.md", (root / "output").read_text())
            self.assertIn(":(literal).github/workflows/check.lock.yml", (root / "output").read_text())
            (root / "output").unlink()
            unplanned.write_text("unexpected\n")
            rejected_unplanned = verify()
            self.assertNotEqual(rejected_unplanned.returncode, 0)
            self.assertFalse((root / "output").exists())
            unplanned.write_text("before\n")
            allowed.write_bytes(b".github/workflows/check.md\0")
            rejected = verify()
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("require compiler regeneration", rejected.stderr)
            self.assertFalse((root / "output").exists())

    def test_agentic_compiler_phases_fail_closed(self):
        helper = WORKFLOW.parents[2] / "scripts/ci/action-update-pr.sh"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "build/action-updates"
            temp = root / "tmp"
            report.mkdir(parents=True)
            temp.mkdir()
            (root / ".gitignore").write_text("build/\ntmp/\n")
            tracked = root / "tracked"
            tracked.write_text("unchanged\n")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", ".gitignore", "tracked"], cwd=root, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture"], cwd=root, check=True,
            )
            (report / "plan").write_bytes(b"fixture\0.github/workflows/check.md:3\0")
            compiler = temp / "compiler"
            compiler.write_text(
                "#!/bin/bash\n"
                "if [[ $1 == version ]]; then\n"
                "  if [[ ${BAD_VERSION:-0} == 1 ]]; then echo 'gh aw version v0.0.0';\n"
                "  else echo 'gh aw version v1.4.8'; fi\n"
                "  exit 0\n"
                "fi\n"
                "[[ $1 == compile ]] || exit 64\n"
                "[[ ${FAIL_COMPILER:-0} != 1 ]] || exit 1\n"
                "if [[ ${DIRTY_COMPILER:-0} == 1 ]]; then echo changed > tracked; fi\n"
            )
            compiler.chmod(0o755)
            gh = temp / "gh"
            gh.write_text(
                "#!/bin/bash\n"
                '[[ "$*" == *"release download v1.4.8"* ]] || exit 64\n'
                'cp "$FAKE_COMPILER" "$RUNNER_TEMP/agentic-compiler/linux-amd64"\n'
            )
            gh.chmod(0o755)
            checksum = temp / "sha256sum"
            checksum.write_text(
                "#!/bin/bash\n"
                "if [[ ${BAD_CHECKSUM:-0} == 1 ]]; then echo 'bad  fixture'; exit 0; fi\n"
                "echo '706ecc3eb412d19e0fa4059c87bf8e18c945e61d1e599792697e76886a567826  fixture'\n"
            )
            checksum.chmod(0o755)
            env = {**os.environ, "PATH": f"{temp}:{os.defpath}", "RUNNER_TEMP": str(temp),
                   "FAKE_COMPILER": str(compiler)}

            def run(phase, **extra):
                return subprocess.run(
                    ["bash", str(helper), phase], cwd=root, env={**env, **extra},
                    text=True, capture_output=True, check=False,
                )

            for failure in ("FAIL_COMPILER", "BAD_VERSION", "BAD_CHECKSUM"):
                with self.subTest(failure=failure):
                    failed = run("compiler-baseline", **{failure: "1"})
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertFalse((report / "agentic-compiler-ready").exists())
            baseline = run("compiler-baseline")
            self.assertEqual(baseline.returncode, 0, baseline.stderr)
            self.assertTrue((report / "agentic-compiler-ready").exists())
            failed = run("compiler-regenerate", FAIL_COMPILER="1")
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((report / "agentic-compiled").exists())
            regenerated = run("compiler-regenerate")
            self.assertEqual(regenerated.returncode, 0, regenerated.stderr)
            self.assertTrue((report / "agentic-compiled").exists())
            (report / "agentic-compiler-ready").unlink()
            dirty = run("compiler-baseline", DIRTY_COMPILER="1")
            self.assertNotEqual(dirty.returncode, 0)
            self.assertFalse((report / "agentic-compiler-ready").exists())

    def test_gates_run_after_failed_dependencies_but_not_cancelled_workflows(self):
        for job in ("ci-summary", "ci-result"):
            with self.subTest(job=job):
                conditions = re.findall(
                    r"^    if: (.+)$", self.jobs[job], re.MULTILINE,
                )
                # Keep failed prerequisites visible and release cancelled runs.
                condition = "${{ !cancelled() }}"
                if job == "ci-summary":
                    condition = (
                        "${{ !cancelled() && (github.event_name != 'pull_request' || "
                        "!github.event.pull_request.draft) }}"
                    )
                self.assertEqual(conditions, [condition])

    def test_container_cleanup_remains_unconditional(self):
        cleanup = re.findall(
            r"^        name: Stop PHP development container\n"
            r"        if: (.+)\n"
            r"        run: bash scripts/make/make\.sh ci-stop$",
            self.workflow, re.MULTILINE,
        )

        self.assertTrue(cleanup, "Expected unconditional container cleanup")
        self.assertTrue(all(condition == "${{ always() }}" for condition in cleanup))

    def test_every_bootstrap_consumer_finishes_with_container_cleanup(self):
        consumers = {
            name: body for name, body in self.jobs.items()
            if "uses: ./.github/actions/php-bootstrap\n" in body
        }

        self.assertIn("test", consumers)

        for name, body in consumers.items():
            with self.subTest(job=name):
                if name == "lint-configuration":
                    self.assertTrue(body.rstrip().endswith("run: bash scripts/make/make.sh ci-stop"))
                elif name == "report":
                    self.assertTrue(body.rstrip().endswith("run: bash scripts/make/make.sh ci-stop"))
                    self.assertIn(
                        "if: ${{ always() && steps.bootstrap.outcome != 'skipped' }}", body,
                    )
                else:
                    self.assertTrue(body.rstrip().endswith("- *stop_php_step"))
                    self.assertEqual(body.count("- *stop_php_step"), 1)

    def test_gate_scripts_are_checked_out_without_prerequisite_success_guards(self):
        for job, script in (
            ("ci-summary", "ci-prerequisite-gate.sh"),
            ("ci-result", "ci-result-gate.sh"),
        ):
            with self.subTest(job=job):
                steps = self.jobs[job].split("    steps:\n", 1)[1]

                if job == "ci-result":
                    steps, count = re.subn(
                        r"\n      - name: Block draft pull requests\n.*?(?=\n      - )",
                        "", steps, flags=re.DOTALL,
                    )

                    self.assertEqual(count, 1)

                self.assertEqual(
                    steps.split("        env:\n", 1)[0],
                    "      - *harden_runner_step\n\n"
                    "      - *checkout_step\n\n"
                    "      - *checkout_retry_wait_step\n\n"
                    "      - *checkout_retry_step\n\n"
                    f"      - name: Validate {'prerequisite' if job == 'ci-summary' else 'final'} job results\n",
                )
                self.assertEqual(
                    re.findall(r"^        run: (.+)$", steps, re.MULTILINE),
                    [f"bash scripts/ci/{script}"],
                )
                self.assertNotIn("        if:", steps)

    def test_every_php_consumer_diagnoses_failure_before_cleanup(self):
        for name, body in self.jobs.items():
            if "uses: ./.github/actions/php-bootstrap\n" not in body:
                continue

            with self.subTest(job=name):
                if name in ("lint-configuration", "report"):
                    self.assertLess(body.index("name: Diagnose PHP container failure"),
                                    body.index("name: Stop PHP development container"))

                    condition = "failure()" + (
                        " && steps.bootstrap.outcome != 'skipped'" if name == "report" else ""
                    )

                    self.assertIn(
                        f"        if: ${{{{ {condition} }}}}\n"
                        "        timeout-minutes: 2\n"
                        "        run: bash scripts/ci/ci-failure-diagnostics.sh\n", body,
                    )
                else:
                    self.assertIn(
                        "      - *failure_diagnostics_step\n      - *stop_php_step\n", body,
                    )

    def test_core_checkouts_retry_once_without_weakening_failure(self):
        for name, job in self.parsed_jobs.items():
            with self.subTest(job=name):
                steps = job["steps"]
                checkouts = [
                    step for step in steps
                    if step.get("uses", "").startswith("actions/checkout@")
                ]

                self.assertEqual(len(checkouts), 2)
                primary, retry = checkouts
                self.assertEqual(primary["id"], "checkout_primary")
                self.assertTrue(primary["continue-on-error"])
                self.assertEqual(retry["id"], "checkout_retry")
                self.assertEqual(
                    retry["if"],
                    "${{ !cancelled() && steps.checkout_primary.outcome == 'failure' }}",
                )
                self.assertNotIn("continue-on-error", retry)
                self.assertEqual(primary["uses"], retry["uses"])
                self.assertEqual(primary["with"], retry["with"])
                wait = steps[steps.index(primary) + 1]
                self.assertEqual(wait["run"], "sleep 30")
                self.assertEqual(wait["if"], retry["if"])
                self.assertIs(steps[steps.index(primary) + 2], retry)

                condition = retry["if"][4:-3]
                for cancelled in (False, True):
                    for outcome in ("success", "failure", "skipped", "cancelled"):
                        expression = (
                            condition.replace("!cancelled()", repr(not cancelled))
                            .replace("steps.checkout_primary.outcome", repr(outcome))
                            .replace("&&", "and")
                        )
                        self.assertEqual(
                            eval(expression, {"__builtins__": {}}),
                            not cancelled and outcome == "failure",
                        )

    def test_full_history_is_limited_to_history_consumers(self):
        anchors = re.findall(r"^      - &(checkout\w+)\n", self.workflow, re.MULTILINE)
        self.assertEqual(set(anchors), {
            "checkout_step", "checkout_full_history_step", "checkout_retry_wait_step",
            "checkout_retry_step", "checkout_full_history_retry_step",
        })

        history_consumers = {"changes", "gitleaks", "lightweight-analyzers", "report", "statistics"}

        self.assertTrue(history_consumers <= self.jobs.keys())

        for name, job in self.parsed_jobs.items():
            with self.subTest(job=name):
                checkouts = [
                    step for step in job["steps"]
                    if step.get("uses", "").startswith("actions/checkout@")
                ]

                self.assertEqual(len(checkouts), 2)

                for checkout in checkouts:
                    self.assertEqual(
                        checkout["with"]["fetch-depth"], "0" if name in history_consumers else "1",
                    )
                    self.assertFalse(checkout["with"]["persist-credentials"])
                    self.assertRegex(checkout["uses"], r"^actions/checkout@[a-f0-9]{40}$")

                    if name == "report":
                        self.assertEqual(checkout["with"]["ref"], "${{ github.sha }}")

    def test_missing_shared_helper_or_required_inputs_fail_explicitly(self):
        for script in ("ci/ci-prerequisite-gate.sh", "ci/ci-result-gate.sh"):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)

                (root / "ci").mkdir()
                shutil.copyfile(WORKFLOW.parents[2] / "scripts" / script, root / script)

                environment = {"PATH": os.environ["PATH"]}

                missing_helper = subprocess.run(
                    ["bash", str(root / script)], cwd=WORKFLOW.parent, env=environment,
                    text=True, capture_output=True, check=False, timeout=10,
                )

                self.assertNotEqual(missing_helper.returncode, 0)
                self.assertIn("ci-gate-common.sh", missing_helper.stderr)

                shutil.copyfile(
                    WORKFLOW.parents[2] / "scripts/ci/ci-gate-common.sh",
                    root / "ci/ci-gate-common.sh",
                )

                missing_inputs = subprocess.run(
                    ["bash", str(root / script)], cwd=WORKFLOW.parent, env=environment,
                    text=True, capture_output=True, check=False, timeout=10,
                )

                self.assertNotEqual(missing_inputs.returncode, 0)
                self.assertIn("EVENT_NAME: unbound variable", missing_inputs.stderr)

    def test_docker_job_names_identify_target_when_skipped(self):
        for target in ("development", "production"):
            with self.subTest(target=target):
                self.assertEqual(
                    self.parsed_jobs[f"docker-build-{target}"]["name"],
                    f"Build application Docker image ({target})",
                )
                self.assertEqual(
                    self.parsed_jobs[f"docker-scan-{target}"]["name"],
                    f"Scan application Docker image with Trivy ({target})",
                )

    def test_image_scans_consume_build_artifacts_without_rebuilding(self):
        for target in ("development", "production"):
            with self.subTest(target=target):
                build_name = f"docker-build-{target}"
                scan_name = f"docker-scan-{target}"
                build = self.expanded_jobs[build_name]
                scan = self.expanded_jobs[scan_name]
                build_job = self.parsed_jobs[build_name]
                scan_job = self.parsed_jobs[scan_name]
                needs = scan_job["needs"]

                self.assertEqual(set(needs), {"changes", build_name})
                self.assertIn(build_name, self.parsed_jobs["ci-result"]["needs"])
                self.assertIn(scan_name, self.parsed_jobs["ci-result"]["needs"])
                gate = next(step for step in self.parsed_jobs["ci-result"]["steps"]
                            if step.get("name") == "Validate final job results")
                for kind in ("build", "scan"):
                    variable = f"DOCKER_{kind.upper()}_{target.upper()}"
                    self.assertEqual(gate["env"][variable],
                                     f"${{{{ needs.docker-{kind}-{target}.result }}}}")
                for job in (build_job, scan_job):
                    self.assertEqual(job["strategy"]["matrix"]["target"], [target])
                    self.assertFalse(job["strategy"]["fail-fast"])

                self.assertNotIn("aquasecurity/trivy-action@", build)
                self.assertIn("outputs: type=docker,dest=${{ runner.temp }}/docker-image.tar", build)
                self.assertIn("uses: actions/upload-artifact@", build)
                self.assertIn("path: ${{ runner.temp }}/docker-image.tar", build)
                self.assertIn("if-no-files-found: error", build)
                self.assertNotIn("uses: docker/build-push-action@", scan)
                self.assertIn("uses: actions/download-artifact@", scan)
                self.assertIn("path: ${{ runner.temp }}/docker-image", scan)
                self.assertIn("input: ${{ runner.temp }}/docker-image/docker-image.tar", scan)
                self.assertIn("uses: aquasecurity/trivy-action@", scan)
                self.assertIn("exit-code: '1'", scan)
                self.assertIn("severity: 'CRITICAL,HIGH'", scan)
                self.assertIn("ignore-unfixed: true", scan)
                self.assertIn("vuln-type: 'os,library'", scan)
                for content in (build, scan):
                    self.assertIn("name: docker-image-${{ matrix.target }}", content)

                self.assertEqual(
                    build_job["if"],
                    "${{ github.event_name != 'schedule' && needs.changes.outputs.docker == 'true' }}",
                )
                self.assertEqual(
                    scan_job["if"],
                    "${{ !cancelled() && github.event_name != 'schedule' && "
                    "needs.changes.result == 'success' && needs.changes.outputs.docker == 'true' && "
                    f"needs.{build_name}.result == 'success' }}}}",
                )
                download = next(step for step in scan_job["steps"] if step.get("id") == "image")
                self.assertNotIn("if", download)
                self.assertNotIn("continue-on-error", download)
                self.assertNotIn("continue-on-error", scan_job)

                for own_result in ("success", "failure", "cancelled", "skipped"):
                    expression = (
                        scan_job["if"][4:-3].replace("!cancelled()", "True")
                        .replace("github.event_name", repr("pull_request"))
                        .replace("needs.changes.result", repr("success"))
                        .replace("needs.changes.outputs.docker", repr("true"))
                        .replace(f"needs.{build_name}.result", repr(own_result))
                        .replace("&&", "and")
                    )
                    self.assertEqual(eval(expression, {"__builtins__": {}}), own_result == "success")

    def test_split_docker_gate_rejects_build_and_scan_failures(self):
        baseline = {
            "EVENT_NAME": "pull_request", "REF": "refs/heads/master",
            "CHANGES": "success", "CI_SUMMARY": "success",
            "PHP_CHANGED": "true", "TESTS_CHANGED": "true", "DOCKER_CHANGED": "true",
            "STATIC_ANALYZERS": "success", "LIGHTWEIGHT_ANALYZERS": "success",
            "TEST": "success", "REPORT": "success",
            "DOCKER_BUILD_DEVELOPMENT": "success", "DOCKER_BUILD_PRODUCTION": "success",
            "DOCKER_SCAN_DEVELOPMENT": "success", "DOCKER_SCAN_PRODUCTION": "success",
        }

        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory) / "summary"
            baseline["GITHUB_STEP_SUMMARY"] = str(summary)

            for target, sibling in (("development", "production"), ("production", "development")):
                build = f"DOCKER_BUILD_{target.upper()}"
                scan = f"DOCKER_SCAN_{target.upper()}"

                with self.subTest(target=target, scenario="build failure"):
                    summary.write_text("")
                    result = self.run_gate("ci-result", {**baseline, build: "failure", scan: "skipped"})

                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(f"::error::{target.capitalize()} Docker build:", result.stderr)
                    output = summary.read_text()
                    self.assertIn(f"| {target.capitalize()} Trivy scan | Skipped | "
                                  f"The {target} build did not succeed. |", output)
                    self.assertIn(f"| {sibling.capitalize()} Docker build | Passed |", output)
                    self.assertIn(f"| {sibling.capitalize()} Trivy scan | Passed |", output)

                for scan_result in ("failure", "skipped"):
                    with self.subTest(target=target, scenario="missing or failed scan", result=scan_result):
                        summary.write_text("")
                        result = self.run_gate("ci-result", {**baseline, scan: scan_result})

                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(f"::error::{target.capitalize()} Trivy scan: expected result "
                                      f"'success', got '{scan_result}'.", result.stderr)
                        self.assertNotIn(f"The {target} build failed", summary.read_text())

    def test_pr_image_sarif_is_scoped_and_independent_of_scan_result(self):
        scan = self.expanded_jobs["docker-scan-development"]

        self.assertIn("    permissions:\n      contents: read\n      security-events: write\n", scan)
        steps = dict(re.findall(
            r"^      - name: ([^\n]+)\n(.*?)(?=^      - |\Z)",
            scan, re.MULTILINE | re.DOTALL,
        ))
        image = steps["Download Docker image for scanning"]
        blocking = steps["Scan Docker image with Trivy vulnerability scanner"]
        sarif = steps["Generate PR image scan SARIF"]
        upload = steps["Upload PR image scan SARIF"]

        self.assertIn("        id: image\n", image)
        self.assertNotIn("        if:", blocking)
        self.assertLess(scan.index("name: Scan Docker image with Trivy vulnerability scanner"),
                        scan.index("name: Generate PR image scan SARIF"))
        self.assertIn("        id: sarif\n", sarif)
        condition = re.search(r"^        if: \$\{\{ (.+) \}\}$", sarif, re.MULTILINE)

        assert condition is not None
        self.assertEqual(
            condition.group(1),
            "!cancelled() && steps.image.outcome == 'success' && "
            "github.event_name == 'pull_request' && "
            "github.event.pull_request.head.repo.full_name == github.repository",
        )

        for event in ("pull_request", "push", "merge_group", "workflow_dispatch"):
            for same_repo in (False, True):
                for image_result in ("success", "failure", "skipped"):
                    for cancelled in (False, True):
                        with self.subTest(event=event, same_repo=same_repo,
                                          image=image_result, cancelled=cancelled):
                            expression = condition.group(1).replace(
                                "!cancelled()", repr(not cancelled),
                            ).replace("steps.image.outcome", repr(image_result)).replace(
                                "github.event_name", repr(event),
                            ).replace("github.event.pull_request.head.repo.full_name",
                                      repr("owner/repo" if same_repo else "fork/repo")).replace(
                                "github.repository", repr("owner/repo"),
                            ).replace("&&", "and")

                            result = eval(expression, {"__builtins__": {}})

                            self.assertEqual(result, not cancelled and image_result == "success"
                                             and event == "pull_request" and same_repo)

        for item in (blocking, sarif):
            self.assertIn("input: ${{ runner.temp }}/docker-image/docker-image.tar", item)
            self.assertIn("ignore-unfixed: true", item)
            self.assertIn("vuln-type: 'os,library'", item)
            self.assertIn("severity: 'CRITICAL,HIGH'", item)

        self.assertIn("exit-code: '1'", blocking)
        self.assertIn("exit-code: '0'", sarif)
        self.assertIn("uses: aquasecurity/trivy-action@", sarif)
        self.assertIn("format: sarif", sarif)
        self.assertIn("limit-severities-for-sarif: 'true'", sarif)
        self.assertIn("output: trivy-${{ matrix.target }}.sarif", sarif)
        self.assertIn("if: ${{ !cancelled() && steps.sarif.outcome == 'success' }}", upload)
        self.assertIn("uses: github/codeql-action/upload-sarif@", upload)
        self.assertIn("sarif_file: trivy-${{ matrix.target }}.sarif", upload)
        self.assertIn("category: trivy-${{ matrix.target }}", upload)
        self.assertLess(scan.index("name: Generate PR image scan SARIF"),
                        scan.index("name: Upload PR image scan SARIF"))

        without_overview = re.sub(
            r"^      - name: Publish job overview\n.*?(?=^      - |\Z)",
            "", scan, flags=re.MULTILINE | re.DOTALL,
        )

        self.assertNotIn("continue-on-error", without_overview)

    def test_trivy_policies_across_image_workflows(self):
        workflows = {
            "core": self.expanded_jobs["docker-scan-development"],
            "periodic": (WORKFLOWS / "vulnerability-scan.yml").read_text(),
        }
        names = {
            "core": ("Scan Docker image with Trivy vulnerability scanner",
                     "Generate PR image scan SARIF", "Upload PR image scan SARIF"),
            "periodic": ("Scan image with Trivy", "Create Trivy SARIF report",
                         "Upload Trivy SARIF report"),
        }
        trivy_actions = set()

        for workflow_name, content in workflows.items():
            steps = dict(re.findall(
                r"^      - name: ([^\n]+)\n(.*?)(?=^      - |\Z)",
                content, re.MULTILINE | re.DOTALL,
            ))
            blocking, sarif, upload = (steps[name] for name in names[workflow_name])

            with self.subTest(workflow=workflow_name):
                for step in (blocking, sarif):
                    action = re.search(
                        r"^        uses: (aquasecurity/trivy-action@[a-f0-9]{40})",
                        step, re.MULTILINE,
                    )

                    assert action is not None

                    trivy_actions.add(action.group(1))

                    self.assertRegex(step, r"(?m)^          ignore-unfixed: '?true'?$")
                    self.assertIn("          vuln-type: 'os,library'\n", step)
                    self.assertIn("          severity: 'CRITICAL,HIGH'\n", step)

                self.assertIn("          exit-code: '1'\n", blocking)
                self.assertIn("          exit-code: '0'\n", sarif)
                self.assertIn("          format: sarif\n", sarif)
                self.assertIn("          output: trivy-${{ matrix.target }}.sarif\n", sarif)
                self.assertIn("          sarif_file: trivy-${{ matrix.target }}.sarif\n", upload)
                self.assertIn("          category: trivy-${{ matrix.target }}\n", upload)
                self.assertNotIn("continue-on-error", blocking)

                if workflow_name == "core":
                    self.assertIn("          limit-severities-for-sarif: 'true'\n", sarif)
                else:
                    self.assertNotIn("limit-severities-for-sarif:", sarif)

        self.assertEqual(len(trivy_actions), 1)

    def test_image_tags_are_valid_and_independent_of_git_ref_names(self):
        build = self.expanded_jobs["docker-build-development"]
        tags = re.findall(r"^          tags: (.+)$", build, re.MULTILINE)

        self.assertEqual(tags, [
            "symfony-flex-backend:ci-${{ github.sha }}-${{ matrix.target }}",
        ])
        self.assertNotIn("github.ref_name", build)
        self.assertNotIn("DOCKER_TAG", build)
        self.assertNotIn("steps.vars", build)

        for sha in ("a" * 40, "0123456789abcdef" * 2 + "01234567"):
            for target in ("development", "production"):
                with self.subTest(sha=sha, target=target):
                    image = tags[0].replace("${{ github.sha }}", sha).replace(
                        "${{ matrix.target }}", target,
                    )

                    tag = image.split(":", 1)[1]

                    self.assertRegex(tag, r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
                    self.assertEqual(tag, f"ci-{sha}-{target}")

    def run_gate(self, job, environment):
        """Run the Bash gate named in the workflow with the fixture's CI inputs."""
        script = re.search(
            r"^        run: bash (scripts/ci/ci-[\w-]+\.sh)$",
            self.jobs[job], re.MULTILINE,
        )

        assert script is not None, f"Missing result script for {job}"

        return subprocess.run(
            ["bash", str(WORKFLOW.parents[2] / script.group(1))],
            cwd=WORKFLOW.parent,
            env=dict(os.environ, **environment),
            text=True, capture_output=True, check=False, timeout=10,
        )

    def test_actual_scripts_preserve_result_validation(self):
        labels = {
            "CHANGES": "Change detection",
            "SECURITY_CHECK": "Dependency security",
            "DOCKER_UPDATES": "Docker image updates",
            "DOCKER_PINS": "Docker pin verification",
            "GITLEAKS": "Gitleaks",
            "LINT_CONFIGURATION": "Configuration lint",
            "LINT_DOCUMENTATION": "Documentation lint",
            "LINT_WORKFLOWS": "Workflow validation",
            "STATIC_ANALYZERS": "Static analyzer matrix",
            "LIGHTWEIGHT_ANALYZERS": "Lightweight analyzers",
            "CI_SUMMARY": "Prerequisite gate",
            "TEST": "PHPUnit",
            "DOCKER_BUILD_DEVELOPMENT": "Development Docker build",
            "DOCKER_BUILD_PRODUCTION": "Production Docker build",
            "DOCKER_SCAN_DEVELOPMENT": "Development Trivy scan",
            "DOCKER_SCAN_PRODUCTION": "Production Trivy scan",
            "REPORT": "External reporting",
        }

        for job in ("ci-summary", "ci-result"):
            result_names = re.findall(
                r"^          (\w+): \$\{\{ needs\.[\w-]+\.result \}\}$",
                self.jobs[job], re.MULTILINE,
            )

            self.assertTrue(result_names, f"Missing result bindings for {job}")

            for event in ("pull_request", "push", "merge_group",
                          "workflow_dispatch", "schedule"):
                environment = dict.fromkeys(result_names, "success")

                environment.update(EVENT_NAME=event,
                                   DOCUMENTATION_CHANGED="true", REF="refs/heads/master")

                flags = re.findall(
                    r"^          (\w+): \$\{\{ needs\.changes\.outputs\.\w+ \}\}$",
                    self.jobs[job], re.MULTILINE,
                )

                environment.update(dict.fromkeys(flags, "true"))

                if job == "ci-result" and event in ("merge_group", "workflow_dispatch"):
                    environment["REPORT"] = "skipped"

                if event == "schedule":
                    periodic = {"SECURITY_CHECK", "DOCKER_UPDATES", "CI_SUMMARY"}

                    for name in result_names:
                        if name not in periodic:
                            environment[name] = "skipped"

                with self.subTest(job=job, event=event):
                    result = self.run_gate(job, environment)

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn("::error::", result.stderr)

                # Vary one result at a time so each rejection identifies its own dependency.
                for name in result_names:
                    for status in ("success", "failure", "cancelled", "skipped", "", "unknown"):
                        if status == environment[name]:
                            continue

                        with self.subTest(job=job, event=event, name=name, status=status):
                            result = self.run_gate(job, dict(environment, **{name: status}))

                            self.assertNotEqual(result.returncode, 0, result.stdout)
                            self.assertEqual(
                                result.stderr,
                                f"::error::{labels[name]}: expected result "
                                f"'{environment[name]}', got '{status}'.\n",
                            )


if __name__ == "__main__":
    unittest.main()
