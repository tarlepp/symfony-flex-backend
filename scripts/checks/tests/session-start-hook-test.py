#!/usr/bin/env python3
"""Verify the repository sessionStart hook contract with offline fixtures."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "scripts/hooks/session-start.sh"
GUIDANCE = (
    "AGENTS.md",
    "CLAUDE.md",
    "README.md",
    ".github/copilot-instructions.md",
    "doc/AI_RULES.md",
)


class SessionStartHookTest(unittest.TestCase):
    """Cover the sessionStart hook's externally visible behavior."""

    def setUp(self):
        self.assertTrue(HOOK.is_file(), "the sessionStart hook should be installed")
        self.assertTrue(HOOK.stat().st_mode & 0o111, "the sessionStart hook should be executable")

        self.work = Path(tempfile.mkdtemp(prefix="session-start-hook-test-"))
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.root = self.work / "checkout"
        self.root.mkdir()
        self.hook = self.root / "scripts/hooks/session-start.sh"
        self.hook.parent.mkdir(parents=True)
        shutil.copyfile(HOOK, self.hook)
        self.hook.chmod(0o755)
        self.bin = self.work / "bin"
        self.bin.mkdir()
        self.write_docker_mock("running")

        for relative_path in GUIDANCE:
            path = self.root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("synthetic guidance\n", encoding="utf-8")

        (self.root / "tracked.txt").write_text("baseline\n", encoding="utf-8")
        (self.root / "nested").mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic Test")
        self.git("config", "user.email", "synthetic@example.invalid")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "fixture baseline")
        self.git("checkout", "-q", "-b", "feature/session-start")

    def git(self, *arguments):
        subprocess.run(["git", "-C", str(self.root), *arguments], check=True, capture_output=True)

    def write_docker_mock(self, mode):
        (self.bin / "docker-mode").write_text(mode, encoding="utf-8")
        docker = self.bin / "docker"
        docker.write_text(
            """#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

if os.environ.get("DOCKER_HOST") != "unix:///var/run/docker.sock":
    sys.stderr.write("docker endpoint override leaked\\n")
    sys.exit(41)
if os.environ.get("DOCKER_CONTEXT"):
    sys.stderr.write("docker context override leaked\\n")
    sys.exit(42)
if "--host" not in sys.argv or "unix:///var/run/docker.sock" not in sys.argv:
    sys.stderr.write("local Docker socket was not selected\\n")
    sys.exit(43)

mode = Path(__file__).with_name("docker-mode").read_text(encoding="utf-8")
if mode == "slow":
    time.sleep(2)
elif mode == "failed":
    sys.stderr.write("private-docker-diagnostic\\n")
    sys.exit(44)
elif mode == "running":
    print("symfony-backend-php-fpm\\trunning")
elif mode == "stopped":
    print("symfony-backend-php-fpm\\texited")
""",
            encoding="utf-8",
        )
        docker.chmod(0o755)

    def environment(self, binary_path=None, overrides=None):
        env = {
            "PATH": str(binary_path) if binary_path else str(self.bin) + os.pathsep + os.environ["PATH"],
            "HOME": str(self.work / "private-home"),
            "DOCKER_HOST": "tcp://private-docker.invalid",
            "DOCKER_CONTEXT": "private-context",
            "DOCKER_CONFIG": str(self.work / "private-docker-config"),
            "GIT_DIR": str(self.work / "private-git-dir"),
            "GIT_WORK_TREE": str(self.work / "private-git-worktree"),
            "GIT_CONFIG": str(self.work / "private-git-config"),
        }
        if overrides:
            env.update(overrides)
        return env

    def run_hook(self, payload, env=None, timeout=5):
        if isinstance(payload, str):
            input_data = payload
        else:
            input_data = json.dumps(payload)

        return subprocess.run(
            [str(self.hook)],
            input=input_data,
            cwd=self.root,
            env=env or self.environment(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def context(self, result):
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1, result.stdout)
        document = json.loads(lines[0])
        self.assertIsInstance(document, dict)
        self.assertIsInstance(document.get("additionalContext"), str)
        return document["additionalContext"]

    def assert_no_private_values(self, result, *values):
        for value in values:
            self.assertNotIn(value, result.stdout)
            self.assertNotIn(value, result.stderr)

    def minimal_path(self, excluded=()):
        destination = self.work / ("minimal-" + "-".join(sorted(excluded)))
        destination.mkdir()
        for name in ("base64", "bash", "dirname", "env", "head", "jq", "python3", "sleep", "timeout", "tr"):
            if name in excluded:
                continue
            executable = shutil.which(name)
            if executable:
                (destination / name).symlink_to(executable)
        if "docker" not in excluded:
            (destination / "docker").symlink_to(self.bin / "docker")
        if "git" not in excluded:
            executable = shutil.which("git")
            if executable:
                (destination / "git").symlink_to(executable)
        return destination

    def test_hook_is_installed_and_executable(self):
        self.assertTrue(self.hook.is_file())
        self.assertTrue(self.hook.stat().st_mode & 0o111)

    def test_clean_nested_checkout_reports_branch_guidance_and_container(self):
        result = self.run_hook({"cwd": str(self.root / "nested"), "initialPrompt": "private-prompt"})
        context = self.context(result)

        self.assertIn("branch=feature/session-start", context)
        self.assertIn("tracked work=no", context)
        self.assertIn("untracked work=no", context)
        self.assertIn("checkout=verified", context)
        self.assertIn("PHP dev container=running", context)
        for path in GUIDANCE:
            self.assertIn(f"{Path(path).name}=available", context)
        self.assert_no_private_values(result, "private-prompt")

    def test_unicode_checkout_and_branch_are_sanitized(self):
        unicode_root = self.work / "checkout-å"
        self.root.rename(unicode_root)
        self.root = unicode_root
        self.hook = self.root / "scripts/hooks/session-start.sh"
        self.git("checkout", "-q", "-b", "feature/café")

        result = self.run_hook({"cwd": str(self.root), "initialPrompt": "private-é"})
        context = self.context(result)

        self.assertIn("checkout=verified", context)
        self.assertIn("branch=feature/caf?", context)
        self.assertIn("tracked work=no", context)
        self.assertIn("untracked work=no", context)
        self.assert_no_private_values(result, str(self.root), "private-é")

    def test_tracked_and_untracked_work_are_reported_without_names(self):
        tracked_name = "tracked.txt"
        untracked_name = "untracked-private-sentinel.txt"
        (self.root / "tracked.txt").write_text("changed\n", encoding="utf-8")
        (self.root / untracked_name).write_text("untracked\n", encoding="utf-8")

        result = self.run_hook({"cwd": str(self.root)})
        context = self.context(result)

        self.assertIn("tracked work=yes", context)
        self.assertIn("untracked work=yes", context)
        self.assert_no_private_values(result, tracked_name, untracked_name)

    def test_detached_head_is_reported(self):
        self.git("checkout", "-q", "--detach")

        result = self.run_hook({"cwd": str(self.root)})
        context = self.context(result)

        self.assertIn("branch=detached", context)

    def test_missing_guidance_is_reported(self):
        (self.root / "CLAUDE.md").unlink()

        result = self.run_hook({"cwd": str(self.root)})
        context = self.context(result)

        self.assertIn("CLAUDE.md=missing", context)

    def test_outside_checkout_is_not_accepted(self):
        outside = self.work / "outside"
        outside.mkdir()

        result = self.run_hook({"cwd": str(outside)})
        context = self.context(result)

        self.assertIn("checkout=unavailable", context)
        self.assertIn("branch=unknown", context)
        self.assertIn("tracked work=unknown", context)
        self.assertIn("untracked work=unknown", context)

    def test_nested_repository_is_not_mistaken_for_checkout(self):
        nested = self.root / "nested-repository"
        nested.mkdir()
        subprocess.run(["git", "-C", str(nested), "init", "-q"], check=True, capture_output=True)

        result = self.run_hook({"cwd": str(nested)})
        context = self.context(result)

        self.assertIn("checkout=unavailable", context)
        self.assertIn("branch=unknown", context)
        self.assertIn("tracked work=unknown", context)

    def test_symlink_escape_is_rejected(self):
        outside = self.work / "outside"
        outside.mkdir()
        link = self.root / "escape"
        link.symlink_to(outside, target_is_directory=True)

        result = self.run_hook({"cwd": str(link)})
        context = self.context(result)

        self.assertIn("checkout=unavailable", context)
        self.assertIn("branch=unknown", context)

    def test_malformed_and_wrong_type_payloads_are_explicit(self):
        payloads = (
            "{private-malformed-sentinel",
            json.dumps({"initialPrompt": "private-prompt-sentinel"}),
            json.dumps({"cwd": 12, "initialPrompt": "private-prompt-sentinel"}),
            json.dumps(["private-array-sentinel"]),
            json.dumps({"cwd": str(self.root)}) + " " + json.dumps({"cwd": str(self.root)}),
            json.dumps({"cwd": str(self.root)}) + "\x00",
            json.dumps({"cwd": "x" * 65537, "initialPrompt": "private-prompt-sentinel"}),
        )

        for payload in payloads:
            with self.subTest(payload_length=len(payload)):
                result = self.run_hook(payload)
                context = self.context(result)
                self.assertIn("input=malformed", context)
                self.assertIn("branch=unknown", context)
                self.assert_no_private_values(result, "private-malformed-sentinel", "private-prompt-sentinel")

    def test_control_characters_in_cwd_are_rejected_as_data(self):
        marker = self.work / "path-injection-ran"
        result = self.run_hook(
            {
                "cwd": f"{self.root}\n; touch {marker}",
                "initialPrompt": "private-prompt-sentinel",
            }
        )

        context = self.context(result)

        self.assertIn("input=malformed", context)
        self.assertFalse(marker.exists())
        self.assert_no_private_values(result, str(marker), "private-prompt-sentinel")

    def test_shell_metacharacters_and_control_characters_remain_data(self):
        sentinel = self.work / "must-not-be-created"
        prompt = f"'; touch {sentinel}; $(id) private-prompt-sentinel\\n"
        result = self.run_hook(
            {
                "cwd": str(self.root),
                "initialPrompt": prompt,
                "private": "private-payload-sentinel",
            }
        )

        self.context(result)
        self.assertFalse(sentinel.exists())
        self.assert_no_private_values(result, "private-prompt-sentinel", "private-payload-sentinel")

    def test_missing_jq_uses_fixed_json_fallback(self):
        result = self.run_hook({"cwd": str(self.root)}, env=self.environment(self.minimal_path(("jq",))))
        context = self.context(result)

        self.assertIn("jq missing", context)
        self.assertIn("unknown", context)

    def test_missing_timeout_is_explicit(self):
        result = self.run_hook(
            {"cwd": str(self.root)},
            env=self.environment(self.minimal_path(("timeout",))),
        )
        context = self.context(result)

        self.assertIn("missing prerequisite timeout", context)
        self.assertIn("statuses unknown", context)

    def test_missing_env_is_explicit(self):
        result = self.run_hook(
            {"cwd": str(self.root)},
            env=self.environment(self.minimal_path(("env",))),
        )
        context = self.context(result)

        self.assertIn("missing prerequisite env", context)
        self.assertIn("statuses unknown", context)

    def test_missing_git_and_docker_are_explicit(self):
        missing_git = self.run_hook(
            {"cwd": str(self.root)},
            env=self.environment(self.minimal_path(("git",))),
        )
        git_context = self.context(missing_git)
        self.assertIn("missing prerequisite Git", git_context)
        self.assertIn("branch=unknown", git_context)

        missing_docker = self.run_hook(
            {"cwd": str(self.root)},
            env=self.environment(self.minimal_path(("docker",))),
        )
        docker_context = self.context(missing_docker)
        self.assertIn("missing prerequisite Docker", docker_context)
        self.assertIn("PHP dev container=unknown", docker_context)

    def test_docker_stopped_and_failure_states_are_distinguished(self):
        self.write_docker_mock("stopped")
        stopped = self.run_hook({"cwd": str(self.root)})
        self.assertIn("PHP dev container=stopped", self.context(stopped))

        self.write_docker_mock("failed")
        failed = self.run_hook({"cwd": str(self.root)})
        failed_context = self.context(failed)
        self.assertIn("PHP dev container=unknown", failed_context)
        self.assert_no_private_values(failed, "private-docker-diagnostic")

    def test_git_failure_does_not_report_success(self):
        failing_bin = self.work / "failing-git"
        failing_bin.mkdir()
        for name in ("base64", "bash", "dirname", "env", "head", "jq", "python3", "sleep", "timeout", "tr"):
            executable = shutil.which(name)
            if executable:
                (failing_bin / name).symlink_to(executable)
        (failing_bin / "docker").symlink_to(self.bin / "docker")
        git = failing_bin / "git"
        git.write_text("#!/bin/sh\nprintf '%s\\n' private-git-diagnostic >&2\nexit 45\n", encoding="utf-8")
        git.chmod(0o755)

        result = self.run_hook({"cwd": str(self.root)}, env=self.environment(failing_bin))
        context = self.context(result)

        self.assertIn("checkout=unavailable", context)
        self.assertIn("branch=unknown", context)
        self.assertIn("tracked work=unknown", context)
        self.assert_no_private_values(result, "private-git-diagnostic")

    def test_git_timeout_is_bounded_and_unknown(self):
        slow_bin = self.work / "slow-git"
        slow_bin.mkdir()
        for name in ("base64", "bash", "dirname", "env", "head", "jq", "python3", "sleep", "timeout", "tr"):
            executable = shutil.which(name)
            if executable:
                (slow_bin / name).symlink_to(executable)
        (slow_bin / "docker").symlink_to(self.bin / "docker")
        git = slow_bin / "git"
        git.write_text("#!/bin/bash\nsleep 2\n", encoding="utf-8")
        git.chmod(0o755)

        started = time.monotonic()
        result = self.run_hook({"cwd": str(self.root)}, env=self.environment(slow_bin), timeout=3)
        elapsed = time.monotonic() - started
        context = self.context(result)

        self.assertLess(elapsed, 1.5)
        self.assertIn("branch=unknown", context)
        self.assertIn("tracked work=unknown", context)

    def test_docker_timeout_is_bounded_and_unknown(self):
        self.write_docker_mock("slow")

        started = time.monotonic()
        result = self.run_hook({"cwd": str(self.root)}, timeout=3)
        elapsed = time.monotonic() - started
        context = self.context(result)

        self.assertLess(elapsed, 1.5)
        self.assertIn("PHP dev container=unknown", context)

    def test_hook_does_not_mutate_checkout(self):
        index = self.root / ".git/index"
        index_before = (index.read_bytes(), index.stat().st_mtime_ns)
        tree_before = sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if ".git" not in path.relative_to(self.root).parts
        )

        result = self.run_hook({"cwd": str(self.root)})
        self.context(result)

        self.assertEqual(index_before, (index.read_bytes(), index.stat().st_mtime_ns))
        tree_after = sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if ".git" not in path.relative_to(self.root).parts
        )
        self.assertEqual(tree_before, tree_after)


if __name__ == "__main__":
    unittest.main()
