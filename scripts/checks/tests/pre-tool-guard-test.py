#!/usr/bin/env python3
"""Test the repository pre-tool guard against synthetic hook payloads."""

#
# Usage:
#   From the repository root inside the PHP development container:
#     python3 scripts/checks/tests/pre-tool-guard-test.py
#   From the repository root on the Docker host:
#     make lint-workflows
#
# Requirements:
#   Python 3, Bash, head with `-c`, and jq 1.6 or newer for normal cases.
#
# Details:
#   Synthetic payloads exercise the executable hook, output contract,
#   conservative syntax handling, bounded input, and sanitized failures.
#   Tests do not invoke Git or contact external services.
#
# Callers:
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` runs this suite.
#

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / ".github/hooks/pre-tool-guard.sh"
HOOK_CONFIG = ROOT / ".github/hooks/pre-tool-guard.json"
DENY = {
    "permissionDecision": "deny",
    "permissionDecisionReason": "Blocked by the repository pre-tool guard: "
    "recognized destructive Git command.",
}


class PreToolGuardTest(unittest.TestCase):
    def test_configuration_references_direct_executable_and_five_second_timeout(self):
        configuration = json.loads(HOOK_CONFIG.read_text(encoding="utf-8"))

        self.assertEqual(configuration["version"], 1)
        self.assertEqual(
            configuration["hooks"]["preToolUse"],
            [{
                "type": "command",
                "command": "./.github/hooks/pre-tool-guard.sh",
                "cwd": ".",
                "timeoutSec": 5,
            }],
        )
        self.assertTrue(HOOK.is_file())
        self.assertTrue(os.access(HOOK, os.X_OK))

    def run_hook(
        self,
        command: str | None = None,
        *,
        payload: str | None = None,
        environment: dict[str, str] | None = None,
        raw: bytes | None = None,
    ) -> subprocess.CompletedProcess[str]:
        if raw is None:
            if payload is None:
                payload = json.dumps({
                    "toolName": "bash",
                    "toolArgs": {"command": command},
                })

            input_data = payload

        process_environment = dict(os.environ)

        if environment:
            process_environment.update(environment)

        if raw is not None:
            result = subprocess.run(
                [str(HOOK)],
                input=raw,
                text=False,
                capture_output=True,
                check=False,
                timeout=3,
                env=process_environment,
            )

            return subprocess.CompletedProcess(
                result.args,
                result.returncode,
                result.stdout.decode("utf-8", errors="replace"),
                result.stderr.decode("utf-8", errors="replace"),
            )

        return subprocess.run(
            [str(HOOK)], input=input_data, text=True, capture_output=True,
            check=False, timeout=3, env=process_environment,
        )

    def assert_no_decision(
        self,
        result: subprocess.CompletedProcess[str],
        *,
        secret: str | None = None,
    ) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "{}\n")

        if secret:
            self.assertNotIn(secret, result.stdout + result.stderr)

    def assert_denied(self, command: str) -> None:
        result = self.run_hook(command)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), DENY)
        self.assertEqual(result.stderr, "")

    def test_denies_hard_reset(self):
        self.assert_denied("git reset --hard")

    def test_denies_force_clean_variants_and_quoted_words(self):
        commands = (
            "git clean -f",
            "git clean -f;",
            "git clean -fd",
            "git clean -nf",
            "git clean -fe pattern",
            "'git' 'clean' '-f'",
            '"git" "clean" "-f"',
            "git clean '-fd'",
            "git -C '/tmp/work tree' clean -fd",
            "git -C/tmp/repo clean -fd",
            "git -C /tmp -C /repo reset --hard HEAD",
            "git --git-dir /tmp/repo -C /tmp reset --hard",
            "git --exec-path=/tmp reset --hard",
        )

        for command in commands:
            with self.subTest(command=command):
                self.assert_denied(command)

    def test_denies_chains_assignments_and_simple_wrappers(self):
        commands = (
            "printf safe; git reset --hard",
            "false && git clean -fd",
            "true || git clean -f",
            "MODE=review git clean -f",
            "env MODE=review git reset --hard",
            "command git clean -f",
            "env -- MODE=review command -p git clean -fd",
            "env MODE=review command git -C repo reset --hard",
        )

        for command in commands:
            with self.subTest(command=command):
                self.assert_denied(command)

    def test_safe_or_uninspected_commands_return_no_decision(self):
        commands = (
            "git status --short",
            "git reset --soft HEAD",
            "git clean -n",
            "printf 'git reset --hard'",
            "docker compose exec php git reset --hard",
            "git clean --forceful",
            "git clean -e -f",
            "git clean --exclude -f",
            "git clean --exclude=-f",
        )

        for command in commands:
            with self.subTest(command=command):
                self.assert_no_decision(self.run_hook(command))

    def test_ambiguous_shell_syntax_returns_no_decision(self):
        commands = (
            "git reset --hard | cat",
            "git clean -f > /tmp/output",
            "git reset --hard $TARGET",
            'git reset --hard "$TARGET"',
            "git clean -f $(printf value)",
            "git clean -f `printf value`",
            "git reset --hard\nprintf safe",
            "git clean -f && && git reset --hard",
            "git reset --hard &&",
            "git reset --hard 'unterminated",
            "git clean -f *",
        )

        for command in commands:
            with self.subTest(command=command):
                self.assert_no_decision(self.run_hook(command))

    def test_malformed_and_unsupported_payloads_are_sanitized(self):
        secret = "SYNTHETIC_SECRET_MUST_NOT_LEAK"
        payloads = (
            f'{{"toolName":"bash","toolArgs":{{"command":"{secret}"}}',
            json.dumps(["not", "an", "event"]),
            json.dumps({"toolName": secret, "toolArgs": {"command": "git reset --hard"}}),
            json.dumps({"toolName": "bash", "toolArgs": "git reset --hard"}),
            json.dumps({"toolName": "bash", "toolArgs": {"command": 123}}),
        )

        for payload in payloads:
            with self.subTest(payload_kind=len(payload)):
                self.assert_no_decision(
                    self.run_hook(payload=payload),
                    secret=secret,
                )

    def test_oversized_and_raw_or_escaped_nuls_return_no_decision(self):
        oversized_command = "x" * 20_000
        oversized = json.dumps({
            "toolName": "bash",
            "toolArgs": {"command": oversized_command},
        })

        self.assert_no_decision(
            self.run_hook(payload=oversized),
            secret=oversized_command,
        )
        raw_nul = (
            b'{"toolName":"bash","toolArgs":{"command":'
            b'"git reset \x00--hard"}}'
        )
        self.assert_no_decision(self.run_hook(raw=raw_nul))
        escaped_nul = json.dumps({
            "toolName": "bash",
            "toolArgs": {"command": "git reset\x00 --hard"},
        })
        self.assert_no_decision(self.run_hook(payload=escaped_nul))

    def test_missing_or_old_jq_returns_no_decision(self):
        with tempfile.TemporaryDirectory(prefix="pre-tool-guard-no-jq-") as directory:
            bash = shutil.which("bash")
            self.assertIsNotNone(bash)
            assert bash is not None
            (Path(directory) / "bash").symlink_to(bash)

            result = self.run_hook(
                "git reset --hard",
                environment={"PATH": directory},
            )

        self.assert_no_decision(result)
        self.assertIn("jq", result.stderr)

    def test_missing_head_returns_no_decision(self):
        with tempfile.TemporaryDirectory(prefix="pre-tool-guard-no-head-") as directory:
            bash = shutil.which("bash")
            jq = shutil.which("jq")
            self.assertIsNotNone(bash)
            self.assertIsNotNone(jq)
            assert bash is not None
            assert jq is not None
            (Path(directory) / "bash").symlink_to(bash)
            (Path(directory) / "jq").symlink_to(jq)

            result = self.run_hook(
                "git reset --hard",
                environment={"PATH": directory},
            )

        self.assert_no_decision(result)
        self.assertIn("reader", result.stderr)

        old_jq = self.fake_jq("jq-1.5\n")
        result = self.run_hook(
            "git reset --hard",
            environment={"PATH": f"{old_jq.parent}:{os.environ['PATH']}"},
        )

        self.assert_no_decision(result)
        self.assertIn("jq", result.stderr)

    def test_jq_runtime_failure_does_not_leak_diagnostics_or_fail_closed(self):
        secret = "SYNTHETIC_JQ_ERROR_SECRET"
        jq = self.fake_jq("jq-1.6\n", failure=secret)

        result = self.run_hook(
            "git reset --hard",
            environment={"PATH": f"{jq.parent}:{os.environ['PATH']}"},
        )

        self.assert_no_decision(result, secret=secret)
        self.assertIn("parser", result.stderr.lower())

    def fake_jq(self, version: str, *, failure: str = "") -> Path:
        temporary = tempfile.TemporaryDirectory(prefix="pre-tool-guard-fake-jq-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "jq"
        script = (
            "#!/bin/sh\n"
            'if [ "${1:-}" = "--version" ]; then\n'
            f"    printf '%s' {json.dumps(version)}\n"
            "    exit 0\n"
            "fi\n"
        )

        if failure:
            script += f"printf '%s\\n' {json.dumps(failure)} >&2\nexit 9\n"
        else:
            script += "exit 1\n"

        path.write_text(script, encoding="utf-8")
        path.chmod(0o755)

        return path


if __name__ == "__main__":
    unittest.main()
