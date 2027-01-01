#!/usr/bin/env python3
"""Test how Make check targets report output and command failures offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make test-command-output
#     make test-make-check-output
#   To run only this suite from the repository root inside the container:
#     python3 scripts/make/tests/make-check-output-test.py
#
# Requirements:
#   Python 3, Bash, Make, and Linux pseudo-terminal support.
#
# Details:
#   Tests run copied Make recipes and output helpers in a temporary directory.
#   Stubs replace the underlying check commands; a separate case runs the real
#   documentation checker against the fixture root to verify error colors.
#
# Callers:
#   Makefile:
#     - `test-make-check-output` target.
#   Scripts:
#     - `scripts/tests/command-output-contract-test.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

import json
import os
from pathlib import Path
import pty
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
CHECKS = (
    ("sync-composer-php", "Composer PHP patch synchronization",
     "bash scripts/sync-composer-php.sh"),
    ("validate-junit-report", "JUnit report validation",
     "python3 scripts/ci/ci-test-reports.py validate-junit"),
    ("verify-test-reports", "Required test report verification",
     "python3 scripts/ci/ci-test-reports.py verify"),
    ("test-report-summary", "Test report summary",
     "python3 scripts/ci/ci-test-reports.py summary"),
    ("ci-diagnostics", "CI PHP container diagnostics",
     "bash scripts/ci/ci-failure-diagnostics.sh"),
    ("lint-compose", "Compose variants and Dev Container JSON",
     "bash scripts/ci/ci-validate-compose.sh"),
    ("check-composer-cache", "Composer cache configuration and write access",
     "bash scripts/ci/check-composer-cache.sh"),
    ("docker-image-check-updates-advisory", "Docker image version checks (advisory)",
     "./scripts/docker/docker-images.sh check-updates --advisory"),
    ("docker-check-php-minor", "PHP minor readiness",
     "./scripts/docker/docker-images.sh check-php-minor"),
    ("show-workflow-tool-pins", "Workflow-tool pin inventory",
     "python3 scripts/checks/workflow-validator-pins.py scripts/checks/workflow-validators.json"),
    ("lint-composite-action-shell", "Composite action shell validation",
     "python3 scripts/checks/check-composite-action-shell.py --shellcheck /usr/bin/shellcheck .github/actions/php-bootstrap/action.yml"),
    ("show-action-pins", "Current Action and workflow-tool pins",
     "./scripts/checks/check-action-updates.sh --current-pins-md"),
    ("check-workflow-tool-updates", "Workflow tool updates (strict)",
     "./scripts/checks/check-action-updates.sh --tools-only"),
    ("check-action-updates-strict", "Action and workflow-tool updates (strict)",
     "./scripts/checks/check-action-updates.sh"),
    ("check-skills", "Skill, agent, hook, and documentation checks", "python3 scripts/checks/check-skills.py"),
    ("lint-workflows", "GitHub workflows and local action metadata", "bash scripts/checks/lint-workflows.sh"),
    ("check-requirements", "Application runtime requirements", "php ./vendor/bin/requirements-checker"),
    ("test-make-routing", "Make container routing (offline mocked tests)",
     "bash scripts/make/tests/make-container-test.sh"),
    ("test-workflow-tool-updates", "Workflow tool update regressions (offline)",
     "python3 scripts/checks/tests/check-workflow-tool-updates-test.py"),
    ("test-command-output-core", "Shared command output regressions (offline)",
     "python3 scripts/output/tests/command-output-test.py"),
    ("test-make-launcher", "Make launcher regressions (offline)",
     "python3 scripts/make/tests/make-launcher-test.py"),
    ("test-make-check-output", "Make check output regressions (offline)",
     "python3 scripts/make/tests/make-check-output-test.py"),
    ("test-make-quality-output", "Make quality output regressions (offline)",
     "python3 scripts/make/tests/make-quality-output-test.py"),
    ("test-make-lifecycle-output", "Make lifecycle output regressions (offline)",
     "python3 scripts/make/tests/make-lifecycle-output-test.py"),
    ("test-make-information-output", "Make information output regressions (offline)",
     "python3 scripts/make/tests/make-information-output-test.py"),
    ("test-pre-pr-checks", "Pre-PR check selection regressions (offline)",
     "bash scripts/make/tests/pre-pr-checks-test.sh"),
    ("test-check-outcomes", "Checker outcome regressions (offline)",
     "python3 scripts/checks/tests/check-outcomes-test.py"),
    ("test-workflow-output", "Workflow output regressions (offline)",
     "python3 scripts/checks/tests/lint-workflows-output-test.py"),
    ("test-composer-updates", "Composer update regressions (offline)",
     "python3 scripts/checks/tests/composer-updates-test.py"),
    ("test-composite-action-shell", "Composite action shell regressions (offline)",
     "python3 scripts/checks/tests/composite-action-shell-test.py shellcheck"),
    ("test-ci-gates", "CI gate regressions (offline)",
     "python3 scripts/ci/tests/ci-gates-test.py"),
    ("test-analyzer-workflow", "Analyzer workflow regressions (offline)",
     "python3 scripts/ci/tests/analyzer-workflow-test.py"),
    ("test-composer-cache", "Composer cache regressions (offline)",
     "python3 scripts/ci/tests/composer-cache-test.py"),
    ("test-ci-workflow-steps", "Core CI workflow regressions (offline)",
     "python3 scripts/ci/tests/ci-workflow-steps-test.py"),
    ("test-standalone-workflow-steps", "Standalone workflow regressions (offline)",
     "python3 scripts/ci/tests/standalone-workflow-steps-test.py"),
    ("test-docker-image-workflow", "Docker image workflow regressions (offline)",
     "python3 scripts/docker/tests/docker-image-workflow-test.py"),
    ("test-cve-remediation", "CVE remediation regressions (offline)",
     "python3 scripts/docker/tests/cve-remediation-test.py"),
    ("test-local-certificates", "Local HTTPS certificate regressions (offline)",
     "python3 scripts/docker/tests/local-certificates-test.py"),
    ("docker-image-verify-pins", "Repository Dockerfile pins (live registry verification)",
     "./scripts/docker/docker-images.sh verify"),
)


class AiMetadataCheckerTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="ai-metadata-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

        for path in (
            "README.md", "AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md",
            "doc/AI_RULES.md", ".github/pull_request_template.md",
        ):
            self.write(path, "# Fixture\n")

        self.write(".github/skills/README.md", "## Available skills\n\n[Example](example/SKILL.md)\n")
        self.write(
            ".github/skills/example/SKILL.md",
            "---\nname: example\ndescription: Example skill\n---\n# Example\n",
        )
        self.write(
            ".github/agents/worker.agent.md",
            "---\nname: worker\ndescription: Example worker\ntools: ['read']\n"
            "agents: []\nuser-invocable: false\n---\n# Worker\n",
        )

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

        return path

    def check(self):
        return subprocess.run(
            ["python3", str(ROOT / "scripts/checks/check-skills.py"), "--root", str(self.root)],
            text=True, capture_output=True, check=False,
            env=dict(os.environ, COLOR="never", NO_COLOR="1"),
        )

    def test_existing_skill_and_agent_metadata_and_valid_hook_pass(self):
        script = self.write("scripts/hooks/preflight.sh", "#!/bin/sh\n")
        script.chmod(0o755)
        self.write(
            ".github/hooks/preflight.json",
            json.dumps({"version": 1, "hooks": {
                "sessionStart": [{"type": "command", "bash": "./scripts/hooks/preflight.sh",
                                  "timeoutSec": 5}],
            }}),
        )

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_agent_metadata_errors_are_reported(self):
        for metadata, diagnostic in (
            ("name: wrong\ndescription: Valid\nagents: []", "name"),
            ("name: worker\ndescription: Valid\nagents: [missing]", "missing"),
            ("name: worker\ndescription: [invalid]\nagents: []", "description"),
            ("name: worker\nname: worker\ndescription: Valid\nagents: []", "duplicate"),
            ("name: worker\ndescription: Valid\nagents: []\nuser-invocable: nope", "boolean"),
            ("name: worker\ndescription: Valid\nagents: [unterminated", "YAML"),
        ):
            with self.subTest(metadata=metadata):
                self.write(".github/agents/worker.agent.md", f"---\n{metadata}\n---\n# Worker\n")

                result = self.check()

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(diagnostic, result.stderr)

    def test_no_skills_still_reports_agent_and_hook_errors(self):
        shutil.rmtree(self.root / ".github/skills/example")
        self.write(".github/agents/worker.agent.md", "---\nname: wrong\n---\n# Worker\n")
        self.write(".github/hooks/test.json", "{")

        result = self.check()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(".github/skills: no skills found", result.stderr)
        self.assertIn(".github/agents/worker.agent.md: name must match", result.stderr)
        self.assertIn(".github/hooks/test.json: invalid JSON", result.stderr)

    def test_missing_skills_directory_still_reports_agent_and_hook_errors(self):
        shutil.rmtree(self.root / ".github/skills")
        self.write(".github/agents/worker.agent.md", "---\nname: wrong\n---\n# Worker\n")
        self.write(".github/hooks/test.json", "{")

        result = self.check()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(".github/skills: missing skills directory", result.stderr)
        self.assertIn(".github/agents/worker.agent.md: name must match", result.stderr)
        self.assertIn(".github/hooks/test.json: invalid JSON", result.stderr)

    def test_existing_non_executable_hook_script_is_rejected(self):
        script = self.write("scripts/hooks/preflight.sh", "#!/bin/sh\n")
        script.chmod(0o644)
        self.write(".github/hooks/test.json", json.dumps({
            "version": 1, "hooks": {
                "sessionStart": [{"bash": "./scripts/hooks/preflight.sh", "timeoutSec": 5}],
            },
        }))

        result = self.check()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(".github/hooks/test.json: sessionStart script must be executable", result.stderr)

    def test_bare_hook_command_is_rejected_but_relative_paths_are_accepted(self):
        root_script = self.write("preflight.sh", "#!/bin/sh\n")
        root_script.chmod(0o755)
        nested_script = self.write("scripts/hooks/preflight.sh", "#!/bin/sh\n")
        nested_script.chmod(0o755)

        for command in ("preflight.sh", "./preflight.sh", "scripts/hooks/preflight.sh"):
            with self.subTest(command=command):
                self.write(".github/hooks/test.json", json.dumps({
                    "version": 1, "hooks": {
                        "sessionStart": [{"command": command, "timeoutSec": 5}],
                    },
                }))

                result = self.check()

                if "/" not in command:
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(
                        ".github/hooks/test.json: sessionStart requires one direct repository script path",
                        result.stderr,
                    )
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_hook_configuration_is_rejected(self):
        script = self.write("scripts/hooks/preflight.sh", "#!/bin/sh\n")
        script.chmod(0o755)
        for entry, diagnostic in (
            ({"type": "http", "url": "https://example.invalid", "timeoutSec": 5}, "command"),
            ({"bash": "./scripts/hooks/missing.sh", "timeoutSec": 5}, "missing"),
            ({"bash": "./scripts/hooks/preflight.sh --unsafe", "timeoutSec": 5}, "script"),
            ({"bash": "./scripts/hooks/preflight.sh", "timeoutSec": 6}, "timeoutSec"),
            ({"bash": "./scripts/hooks/preflight.sh", "timeoutSec": True}, "timeoutSec"),
            ({"bash": "../outside.sh", "timeoutSec": 5}, "outside"),
            ({"bash": "./scripts/hooks/preflight.sh", "timeoutSec": 5, "cwd": "../"}, "cwd"),
            ({"bash": "./scripts/hooks/preflight.sh", "timeoutSec": 5, "cwd": "\u0000"}, "cwd"),
            ({"bash": "./scripts/hooks/preflight.sh", "timeoutSec": 5, "args": ["extra"]}, "fields"),
        ):
            with self.subTest(entry=entry):
                self.write(".github/hooks/test.json", json.dumps({
                    "version": 1, "hooks": {"preToolUse": [entry]},
                }))

                result = self.check()

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_unknown_hook_event_and_invalid_json_fail(self):
        for content in (
            '{"version": 1, "hooks": {"postToolUse": []}}',
            '{"version": 1, "version": 1, "hooks": {}}',
            "{",
        ):
            with self.subTest(content=content):
                self.write(".github/hooks/test.json", content)

                result = self.check()

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(".github/hooks/test.json", result.stderr)

    def test_existing_skill_inventory_and_link_failures_are_reported(self):
        self.write(".github/skills/README.md", "## Available skills\n\n[Missing](missing/SKILL.md)\n")
        self.write("README.md", "[Broken anchor](doc/AI_RULES.md#missing)\n")

        result = self.check()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("must be listed exactly once", result.stderr)
        self.assertIn("missing anchor", result.stderr)


class MakeCheckOutputTest(unittest.TestCase):
    def setUp(self):
        """Copy the Make and output helpers, replacing the commands they wrap."""
        self.temporary = tempfile.TemporaryDirectory(prefix="make-check-output-")

        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

        for directory in (
            "scripts/make",
            "scripts/make/targets",
            "scripts/make/tests",
            "scripts/output",
            "scripts/checks",
            "scripts/docker",
            "scripts/ci",
            "bin",
        ):
            (self.root / directory).mkdir(parents=True)

        shutil.copyfile(ROOT / "Makefile", self.root / "Makefile")
        shutil.copyfile(
            ROOT / "scripts/make/targets/information.mk",
            self.root / "scripts/make/targets/information.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/quality.mk",
            self.root / "scripts/make/targets/quality.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/checks.mk",
            self.root / "scripts/make/targets/checks.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/tests.mk",
            self.root / "scripts/make/targets/tests.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/reports.mk",
            self.root / "scripts/make/targets/reports.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/setup.mk",
            self.root / "scripts/make/targets/setup.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/lifecycle.mk",
            self.root / "scripts/make/targets/lifecycle.mk",
        )
        shutil.copyfile(
            ROOT / "scripts/make/targets/docker.mk",
            self.root / "scripts/make/targets/docker.mk",
        )

        for name in (
            "output/command-output.sh",
            "output/native-output.sh",
            "output/native-output.py",
            "make/make.sh",
        ):
            shutil.copyfile(ROOT / "scripts" / name, self.root / "scripts" / name)

        # Let the Python output filter run for real even though checks are stubs.
        fixture = (
            "#!/usr/bin/env bash\n"
            "if [[ \"$0\" == */python3 && ( \"${1:-}\" == scripts/output/native-output.py || \"${1:-}\" == */scripts/output/native-output.py ) ]]; then exec /usr/bin/python3 \"$@\"; fi\n"
            "printf '%s\\n' \"$0 $*\" >> \"$CALLS\"\n"
            "if [[ \"${1:-}\" == scripts/checks/tests/composite-action-shell-test.py && $# != 2 ]]; then\n"
            "  echo 'ShellCheck selection must be one argument' >&2; exit 8\n"
            "fi\n"
            "if [[ \"${1:-}\" == scripts/checks/workflow-validator-pins.py && $# != 2 ]]; then exit 8; fi\n"
            "if [[ \"${1:-}\" == scripts/checks/check-composite-action-shell.py && $# != 4 ]]; then exit 8; fi\n"
            "if [[ \"${CHECK_FIXTURE_ENV:-0}\" = 1 && ( -v NATIVE_COLOR || -v OUTPUT_RUN_GROUPED || -v OUTPUT_RUN_TARGET || -v OUTPUT_RUN_TARGET_ACTIVE ) ]]; then\n"
            "  echo 'Focused suite inherited fixture output state' >&2; exit 8\n"
            "fi\n"
            "if [[ \"${1:-}\" == ./vendor/bin/requirements-checker && \"${CHECK_XDEBUG:-0}\" = 1 && \"${XDEBUG_MODE:-}\" != off ]]; then\n"
            "  echo 'Xdebug: [Step Debug] unexpected connection attempt' >&2; exit 8\n"
            "fi\n"
            "if [[ \"${1:-}\" == ./vendor/bin/requirements-checker && \"${CHECKER_COLOR:-0}\" = 1 ]]; then\n"
            "  if [ \"${TERM_PROGRAM:-}\" = Hyper ] || [ \"${EMIT_ANSI:-0}\" = 1 ]; then\n"
            "    printf '\\033[34mSymfony Requirements Checker\\033[0m\\n\\033[32m[OK]\\033[0m\\n'\n"
            "  else printf 'Symfony Requirements Checker\\n[OK]\\n'; fi\n"
            "  printf 'checker diagnostic\\n' >&2\n"
            "  exit \"$FIXTURE_STATUS\"\n"
            "fi\n"
            "printf 'fixture stdout\\n'\n"
            "printf 'fixture diagnostic\\n' >&2\n"
            "exit \"$FIXTURE_STATUS\"\n"
        )

        for name in (
            "bin/python3", "bin/php", "bin/console", "scripts/checks/lint-workflows.sh",
            "scripts/make/tests/make-container-test.sh", "scripts/make/tests/pre-pr-checks-test.sh",
            "scripts/docker/docker-images.sh",
            "scripts/checks/check-action-updates.sh",
            "scripts/ci/ci-failure-diagnostics.sh", "scripts/ci/ci-validate-compose.sh",
            "scripts/ci/check-composer-cache.sh",
            "scripts/sync-composer-php.sh",
        ):
            file = self.root / name

            file.write_text(fixture)
            file.chmod(0o755)

        docker = self.root / "bin/docker"

        docker.write_text("#!/usr/bin/env bash\nexit 0\n")
        docker.chmod(0o755)
        (self.root / "old-Dockerfile").write_text("old Dockerfile fixture\n")

    def run_check(self, target, status=0, color="never", no_color="", run_target="", grouped="0",
                  merged=False):
        """Return the Make result and the fresh command log for one invocation."""
        calls = self.root / "calls"

        calls.write_text("")

        environment = dict(
            os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
            CALLS=str(calls), FIXTURE_STATUS=str(status), NO_COLOR=no_color,
            OUTPUT_RUN_TARGET=run_target,
            OUTPUT_RUN_TARGET_ACTIVE="",
            OUTPUT_RUN_GROUPED=grouped,
            ACTION_FILE=".github/actions/php-bootstrap/action.yml",
            SHELLCHECK="/usr/bin/shellcheck" if target == "lint-composite-action-shell" else "shellcheck",
            OLD_DOCKERFILE=str(self.root / "old-Dockerfile"),
        )

        if target in (
            "test-command-output-core", "test-make-launcher", "test-make-check-output",
            "test-make-quality-output", "test-make-lifecycle-output",
            "test-make-information-output", "test-pre-pr-checks",
            "test-check-outcomes", "test-workflow-output", "test-composer-updates",
            "test-composite-action-shell",
            "test-ci-gates", "test-analyzer-workflow", "test-composer-cache",
            "test-ci-workflow-steps", "test-standalone-workflow-steps",
            "test-docker-image-workflow", "test-cve-remediation",
            "test-local-certificates",
        ):
            environment.update(CHECK_FIXTURE_ENV="1", NATIVE_COLOR="always")

        result = subprocess.run(
            ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
             "INSIDE_DOCKER_CONTAINER=1", "INSIDE_CONTAINER_RUNTIME=0",
             f"COLOR={color}", target],
            cwd=self.root, env=environment, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if merged else subprocess.PIPE, check=False,
        )

        return result, calls.read_text()

    def test_composite_shellcheck_override_is_one_literal_argument(self):
        executable = self.root / "shell check; literal"
        calls = self.root / "calls"

        calls.write_text("")

        result = subprocess.run(
            ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
             "INSIDE_DOCKER_CONTAINER=1", "INSIDE_CONTAINER_RUNTIME=0",
             "test-composite-action-shell", f"SHELLCHECK={executable}"],
            cwd=self.root,
            env={**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                 "CALLS": str(calls), "FIXTURE_STATUS": "0"},
            text=True, capture_output=True, check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(calls.read_text().strip().endswith(
            f"scripts/checks/tests/composite-action-shell-test.py {executable}",
        ))
        self.assertEqual(len(calls.read_text().splitlines()), 1)

    def test_diagnostic_paths_are_literal_arguments(self):
        calls = self.root / "calls"
        action = self.root / "action file; literal.yml"
        executable = self.root / "shell check; literal"
        pins = self.root / "pin file; literal.json"

        for target, overrides, expected in (
            ("lint-composite-action-shell",
             (f"ACTION_FILE={action}", f"SHELLCHECK={executable}"),
             f"scripts/checks/check-composite-action-shell.py --shellcheck {executable} {action}"),
            ("show-workflow-tool-pins", (f"TOOL_PINS_FILE={pins}",),
             f"scripts/checks/workflow-validator-pins.py {pins}"),
        ):
            with self.subTest(target=target):
                calls.write_text("")

                result = subprocess.run(
                    ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
                     "INSIDE_DOCKER_CONTAINER=1", target, *overrides],
                    cwd=self.root,
                    env={**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                         "CALLS": str(calls), "FIXTURE_STATUS": "0"},
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(calls.read_text().strip().endswith(expected), calls.read_text())
                self.assertEqual(len(calls.read_text().splitlines()), 1)

    def test_composite_lint_requires_explicit_inputs(self):
        calls = self.root / "calls"

        for action, executable in (("", ""), ("action.yml", ""), ("", "shellcheck")):
            with self.subTest(action=action, executable=executable):
                calls.write_text("")

                result = subprocess.run(
                    ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
                     "INSIDE_DOCKER_CONTAINER=1", "lint-composite-action-shell",
                     f"ACTION_FILE={action}", f"SHELLCHECK={executable}"],
                    cwd=self.root,
                    env={**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                         "CALLS": str(calls), "FIXTURE_STATUS": "0"},
                    text=True, capture_output=True, check=False,
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ACTION_FILE and SHELLCHECK are required", result.stderr)
                self.assertIn("(exit 64)", result.stderr)
                self.assertEqual(calls.read_text(), "")

    def test_checks_preserve_commands_streams_and_failure_status(self):
        for target, label, command in CHECKS:
            for status in (0, 1, 2, 7, 127):
                with self.subTest(target=target, status=status):
                    result, calls = self.run_check(target, status)

                    self.assertIn("[RUN] " + label, result.stderr)

                    indent = "" if target in (
                        "docker-image-verify-pins", "show-action-pins", "show-workflow-tool-pins",
                        "test-report-summary",
                    ) else "  "

                    self.assertEqual(result.stdout, f"{indent}fixture stdout\n")
                    self.assertIn("fixture diagnostic", result.stderr)

                    arguments = command.partition(" ")[2] or command.removeprefix("./")

                    self.assertTrue(calls.strip().endswith(arguments), calls)
                    self.assertEqual(len(calls.splitlines()), 1)

                    if status == 0:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stderr.count("[OK] " + label), 1)
                        self.assertIn(f"{indent}fixture diagnostic\n[OK] {label}", result.stderr)
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(f"[FAIL] {label} (exit {status})", result.stderr)
                        self.assertIn(f"{indent}fixture diagnostic\n[FAIL] {label}", result.stderr)
                        self.assertIn(f"Error {status}", result.stderr)
                        self.assertNotIn("[OK]", result.stderr)

                    self.assertNotIn("\033", result.stderr)

    def test_sync_requires_readable_explicit_source_before_running_helper(self):
        for source in ("", str(self.root / "missing"), str(self.root)):
            with self.subTest(source=source):
                result, calls = self.run_check_with_sync_source(source)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("OLD_DOCKERFILE must name a readable", result.stderr)
                self.assertNotIn("[OK]", result.stderr)
                self.assertNotIn("[WARN]", result.stderr)
                self.assertEqual(calls, "")

    def run_check_with_sync_source(self, source):
        """Run the Make boundary with a literal explicit source override."""
        calls = self.root / "calls"

        calls.write_text("")

        result = subprocess.run(
            ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
             "INSIDE_DOCKER_CONTAINER=1", "COLOR=never", "sync-composer-php",
             f"OLD_DOCKERFILE={source}"],
            cwd=self.root,
            env={**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                 "CALLS": str(calls), "FIXTURE_STATUS": "0"},
            text=True, capture_output=True, check=False,
        )

        return result, calls.read_text()

    def test_sync_real_helper_reads_literal_source_and_preserves_patch_boundary(self):
        shutil.copyfile(
            ROOT / "scripts/sync-composer-php.sh", self.root / "scripts/sync-composer-php.sh",
        )
        composer = self.root / "bin/composer"

        composer.write_text(
            '#!/bin/bash\nprintf "%s\\n" "$*" >> "$CALLS"\n'
            'if [[ "${FAIL_COMPOSER:-0}" = 1 ]]; then echo "Composer failed" >&2; exit 7; fi\n'
        )
        composer.chmod(0o755)

        source = self.root / "old Dockerfile; literal"

        source.write_text(f"FROM php:8.5.12-fpm-trixie@sha256:{'a' * 64} AS php-upstream\n")
        (self.root / "Dockerfile").write_text(source.read_text())

        tool = self.root / "tools/example"

        tool.mkdir(parents=True)

        for directory in (self.root, tool):
            (directory / "composer.json").write_text(json.dumps({
                "require": {"php": "^8.5.12"}, "config": {"platform": {"php": "8.5.12"}},
            }))
            (directory / "composer.lock").write_text(json.dumps({
                "packages": [], "packages-dev": [], "platform": {"php": "^8.5.12"},
                "platform-overrides": {"php": "8.5.12"},
            }))

        result, calls = self.run_check_with_sync_source(str(source))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PHP tag unchanged", result.stdout)
        self.assertIn("[WARN]", result.stderr)
        self.assertIn("[OK]", result.stderr)
        self.assertEqual(calls.count("validate --no-check-version"), 2)
        self.assertNotIn("--next-minor", calls)

        (self.root / "Dockerfile").write_text(source.read_text().replace("8.5.12", "8.5.13"))

        updated, calls = self.run_check_with_sync_source(str(source))

        self.assertEqual(updated.returncode, 0, updated.stderr)
        self.assertEqual(calls.count("config platform.php 8.5.13"), 2)
        self.assertEqual(calls.count("require php:^8.5.13 --no-update"), 2)
        self.assertEqual(
            calls.count("update --lock --no-install --ignore-platform-req=ext-*"), 2,
        )
        self.assertNotIn("--next-minor", calls)

        (self.root / "Dockerfile").write_text(source.read_text().replace("8.5.12", "8.6.0"))

        failed, calls = self.run_check_with_sync_source(str(source))

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("only apply PHP patch updates", failed.stderr)
        self.assertNotIn("[OK]", failed.stderr)
        self.assertEqual(calls, "")

        (self.root / "Dockerfile").write_text(source.read_text())
        (tool / "composer.lock").unlink()

        failed, calls = self.run_check_with_sync_source(str(source))

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Missing Composer manifest or lockfile", failed.stderr)
        self.assertEqual(calls, "")

    def prepare_real_reports(self):
        """Use the real report helper with isolated, already generated inputs."""
        shutil.copyfile(
            ROOT / "scripts/ci/ci-test-reports.py",
            self.root / "scripts/ci/ci-test-reports.py",
        )
        (self.root / "bin/python3").write_text(
            '#!/usr/bin/env bash\nexec /usr/bin/python3 "$@"\n'
        )

        reports = {
            "build/logs/junit.xml": '<testsuites><testsuite tests="4" assertions="8" '
                                  'failures="1" errors="0" skipped="1"/></testsuites>',
            "build/logs/clover.xml": '<coverage><project><metrics statements="8" '
                                   'coveredstatements="3"/></project></coverage>',
            "build/report/index.html": "<html>Coverage</html>",
            "build/phpmetrics/index.html": "<html>Metrics</html>",
        }

        for name, content in reports.items():
            path = self.root / name

            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

        return reports

    def test_real_report_targets_preserve_summary_and_existing_files(self):
        reports = self.prepare_real_reports()

        for target in ("validate-junit-report", "verify-test-reports", "test-report-summary"):
            for grouped in ("0", "1"):
                with self.subTest(target=target, grouped=grouped):
                    result, _ = self.run_check(
                        target, grouped=grouped, color="always",
                        run_target=target if grouped == "1" else "",
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(
                        result.stdout,
                        "### PHPUnit results\n\n"
                        "| Tests | Assertions | Failures | Errors | Skipped |\n"
                        "|---|---|---|---|---|\n| 4 | 8 | 1 | 0 | 1 |\n\n"
                        "Line coverage: **37.50%** (3/8 statements)\n"
                        if target == "test-report-summary" else "",
                    )
                    self.assertIn("[OK]", result.stderr)

        self.assertEqual(
            {str(path.relative_to(self.root)): path.read_text()
             for path in (self.root / "build").rglob("*") if path.is_file()},
            reports,
        )

    def test_real_report_targets_fail_without_generating_inputs(self):
        reports = self.prepare_real_reports()

        for name in reports:
            (self.root / name).unlink()

        for target in ("validate-junit-report", "verify-test-reports", "test-report-summary"):
            with self.subTest(target=target):
                result, _ = self.run_check(target)

                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("[FAIL]", result.stderr)
                self.assertNotIn("[OK]", result.stderr)
                self.assertIn("\n::error", result.stderr)

                if target == "verify-test-reports":
                    self.assertEqual(result.stderr.count("::error file="), 4)

        self.assertFalse(any(path.is_file() for path in (self.root / "build").rglob("*")))

        (self.root / "build/logs/junit.xml").write_text("<testsuites>")

        result, _ = self.run_check("validate-junit-report")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::Test report validate-junit failed:", result.stderr)
        self.assertEqual((self.root / "build/logs/junit.xml").read_text(), "<testsuites>")

    def test_direct_and_grouped_checks_share_the_same_body_layout(self):
        for target, label, _ in CHECKS:
            for status in (0, 7):
                with self.subTest(target=target, status=status):
                    direct, _ = self.run_check(target, status=status)
                    grouped, _ = self.run_check(target, status=status, run_target=target, grouped="1")

                    self.assertEqual(direct.returncode, grouped.returncode)
                    self.assertEqual(direct.stdout, grouped.stdout)

                    direct_stderr = direct.stderr
                    grouped_stderr = grouped.stderr.replace(f" (make {target})", "")

                    # Make's recipe error includes a line number, not part of the target output.
                    self.assertEqual(direct_stderr, grouped_stderr)

    def test_combined_streams_keep_main_outcome_adjacent_to_output(self):
        for status in (0, 7):
            for grouped in ("0", "1"):
                with self.subTest(status=status, grouped=grouped):
                    result, _ = self.run_check(
                        "test-make-routing", status=status, grouped=grouped, merged=True,
                        run_target="test-make-routing" if grouped == "1" else "",
                    )

                    label = "Make container routing (offline mocked tests)"

                    if grouped == "1":
                        label += " (make test-make-routing)"

                    outcome = f"[OK] {label}" if status == 0 else f"[FAIL] {label} (exit 7)"

                    self.assertIn(f"  fixture diagnostic\n{outcome}\n", result.stdout)
                    self.assertNotIn(f"\n\n{outcome}", result.stdout)

    def test_dependency_checks_indent_their_native_output(self):
        for level in ("latest", "minor", "patch"):
            target = f"check-dependencies-{level}"

            for status in (0, 7):
                with self.subTest(target=target, status=status):
                    direct, calls = self.run_check(target, status=status)
                    grouped, _ = self.run_check(target, status=status, run_target=target, grouped="1")

                    self.assertEqual(direct.returncode, grouped.returncode)
                    self.assertEqual(direct.stdout, "  fixture stdout\n")
                    self.assertEqual(grouped.stdout, direct.stdout)
                    self.assertIn("  fixture diagnostic\n", direct.stderr)
                    self.assertIn("  fixture diagnostic\n", grouped.stderr)
                    self.assertIn("[OK]" if status == 0 else "[FAIL]", grouped.stderr)
                    self.assertIn("php scripts/checks/check-dependencies.php", calls)

    def test_make_color_controls(self):
        for target, label, _ in CHECKS:
            with self.subTest(target=target):
                result, _ = self.run_check(target, color="always")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("\033[34m[RUN]\033[0m " + label, result.stderr)
                self.assertIn("\033[32m[OK]\033[0m " + label, result.stderr)

                result, _ = self.run_check(target, color="always", no_color="1")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("\033", result.stderr)

    def test_requirements_native_color_and_failures(self):
        calls = self.root / "calls"
        environment = dict(
            os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", CALLS=str(calls),
            CHECKER_COLOR="1", FIXTURE_STATUS="0", TERM="xterm", NO_COLOR="", EMIT_ANSI="0",
        )

        environment.pop("NATIVE_COLOR", None)

        command = ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
                   "INSIDE_DOCKER_CONTAINER=1", "check-requirements"]
        plain = "  Symfony Requirements Checker\n  [OK]\n"

        for color, no_color, emit_ansi, expected in (
            ("always", "", "0", True), ("never", "", "1", False),
            ("always", "1", "1", False), ("auto", "", "0", False),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = subprocess.run(
                    command, cwd=self.root, env=dict(environment, COLOR=color, NO_COLOR=no_color, EMIT_ANSI=emit_ansi),
                    capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[34mSymfony Requirements Checker\x1b[0m" in result.stdout, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), plain)
                self.assertIn("checker diagnostic", result.stderr)

        # Auto color needs a terminal on stdout; keep stderr separate.
        for term, no_color, expected in (("xterm", "", True), ("dumb", "", False), ("xterm", "1", False)):
            with self.subTest(term=term, no_color=no_color):
                master, slave = pty.openpty()

                try:
                    result = subprocess.run(
                        ["bash", "scripts/make/make.sh", *command[1:]], cwd=self.root,
                        env=dict(environment, COLOR="auto", NO_COLOR=no_color, TERM=term),
                        stdout=slave, stderr=subprocess.PIPE, check=False,
                    )

                    os.close(slave)
                    slave = -1
                    output = os.read(master, 65536).decode().replace("\r\n", "\n")
                finally:
                    os.close(master)

                    if slave != -1:
                        os.close(slave)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[34mSymfony Requirements Checker\x1b[0m" in output, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", output), plain)

        result = subprocess.run(
            command, cwd=self.root, env=dict(environment, COLOR="always", FIXTURE_STATUS="7"),
            capture_output=True, text=True, check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checker diagnostic", result.stderr)
        self.assertIn("[FAIL]", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

    def test_requirements_disables_xdebug_without_hiding_diagnostics(self):
        calls = self.root / "calls"
        environment = dict(
            os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", CALLS=str(calls),
            XDEBUG_MODE="debug", CHECK_XDEBUG="1", CHECKER_COLOR="1", NO_COLOR="", TERM="xterm",
        )

        for color in ("always", "never"):
            for status in ("0", "7"):
                with self.subTest(color=color, status=status):
                    result = subprocess.run(
                        ["make", "--no-print-directory", "APPLICATION_CONFIG=unused",
                         "INSIDE_DOCKER_CONTAINER=1", f"COLOR={color}", "check-requirements"],
                        cwd=self.root, env=dict(environment, FIXTURE_STATUS=status),
                        capture_output=True, text=True, check=False,
                    )

                    stderr = re.sub(r"\x1b\[[0-9;]*m", "", result.stderr)

                    self.assertEqual(result.returncode == 0, status == "0", stderr)
                    self.assertNotIn("Xdebug:", stderr)
                    self.assertIn("checker diagnostic", stderr)

                    if status == "0":
                        self.assertIn("[OK] Application runtime requirements", stderr)
                    else:
                        self.assertIn("[FAIL] Application runtime requirements (exit 7)", stderr)
                        self.assertNotIn("[OK] Application runtime requirements", stderr)

    def test_pre_pr_requirements_label_includes_make_command_and_indents_output(self):
        result, _ = self.run_check(
            "check-requirements", run_target="check-requirements"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "[RUN] Application runtime requirements (make check-requirements)\n",
            result.stderr,
        )
        self.assertEqual(result.stdout, "  fixture stdout\n")
        self.assertIn("  fixture diagnostic\n", result.stderr)
        self.assertNotIn("[OK] Application runtime requirements\n", result.stderr)
        self.assertIn(
            "[OK] Application runtime requirements (make check-requirements)\n",
            result.stderr,
        )

        failed, _ = self.run_check(
            "check-requirements", status=7, run_target="check-requirements"
        )

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("  fixture diagnostic\n", failed.stderr)
        self.assertIn(
            "[FAIL] Application runtime requirements (make check-requirements) (exit 7)\n",
            failed.stderr,
        )

    def test_documentation_checker_error_label_respects_color_controls(self):
        for color, no_color, expected in (
            ("always", "", "\033[31m[FAIL]\033[0m"),
            ("never", "", "[FAIL]"),
            ("always", "1", "[FAIL]"),
            ("auto", "", "[FAIL]"),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = subprocess.run(
                    ["python3", str(ROOT / "scripts/checks/check-skills.py"),
                     "--root", str(self.root)],
                    env=dict(os.environ, COLOR=color, NO_COLOR=no_color),
                    text=True, capture_output=True, check=False,
                )

                self.assertEqual(result.returncode, 1)
                self.assertIn(expected, result.stderr)

                if expected == "[FAIL]":
                    self.assertNotIn("\033", result.stderr)


if __name__ == "__main__":
    unittest.main()
