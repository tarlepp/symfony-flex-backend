#!/usr/bin/env python3
"""Test Composer automation, major-issue reconciliation and workflow boundaries."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#     make test-composer-updates
#   To run only this suite from the repository root inside the container:
#     python3 scripts/checks/tests/composer-updates-test.py
#
# Details:
#   Commands use temporary fixtures and mocked Composer/GitHub by default.
#   A local Composer repository test exercises the real solver without network.
#
# Callers:
#   Makefile:
#     - `test-composer-updates` target.
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import yaml


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "scripts/checks/update-composer-packages.py"
PHASES = ROOT / "scripts/ci/package-maintenance.sh"
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/composer-updates.yml").read_text())


class ComposerUpdatesTest(unittest.TestCase):
    def test_maintenance_workflows_queue_recovery_without_replacing_pending_runs(self):
        for name in ("docker-image-updates", "composer-updates", "cve-remediation"):
            with self.subTest(workflow=name):
                workflow = yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())

                self.assertEqual(workflow["concurrency"], {
                    "group": (
                        f"{name}-${{{{ github.event_name == 'workflow_run' "
                        "&& github.event.repository.default_branch || github.ref_name }}"
                    ),
                    "cancel-in-progress": False,
                    "queue": "max",
                })

    def test_ci_failure_recovery_is_scoped_to_trusted_generated_prs(self):
        recovery = WORKFLOW["jobs"]["recovery"]
        update = WORKFLOW["jobs"]["update"]
        update_steps = {step.get("id"): step for step in update["steps"]}
        recovery_checkout = next(
            step for step in recovery["steps"] if step.get("name") == "Check out the trusted default branch"
        )
        update_checkout = next(
            step for step in update["steps"] if step.get("name") == "Check out the selected branch"
        )

        self.assertIn("  workflow_run: # zizmor: ignore[dangerous-triggers]", (
            ROOT / ".github/workflows/composer-updates.yml"
        ).read_text())
        self.assertEqual(recovery["permissions"], {
            "actions": "read", "contents": "read", "pull-requests": "read",
        })
        self.assertEqual(recovery["outputs"], {
            "repair": "${{ steps.detect.outputs.repair }}",
            "branch": "${{ steps.detect.outputs.branch }}",
        })
        self.assertEqual(
            recovery_checkout["with"]["ref"],
            "${{ github.event.repository.default_branch }}",
        )
        self.assertEqual(
            recovery["steps"][1]["run"],
            "bash scripts/ci/check-maintenance-pr-recovery.sh",
        )
        self.assertEqual(update["needs"], ["recovery"])
        self.assertIn("needs.recovery.outputs.repair == 'true'", update["if"])
        self.assertEqual(
            update_checkout["with"]["ref"],
            "${{ github.event_name == 'workflow_run' && github.event.repository.default_branch || github.ref_name }}",
        )
        self.assertEqual(
            update_steps["pull-request"]["with"]["base"],
            "${{ github.event_name == 'workflow_run' && github.event.repository.default_branch || github.ref_name }}",
        )
        self.assertEqual(
            update_steps["pull-request"]["with"]["branch"],
            "${{ github.event_name == 'workflow_run' && needs.recovery.outputs.branch || steps.details.outputs.branch }}",
        )
        self.assertNotIn("pull_request_target", (
            ROOT / ".github/workflows/composer-updates.yml"
        ).read_text())

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="composer-updates-")

        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

        self.reports = self.root / "build/composer-updates"
        self.reports.mkdir(parents=True)

        self.bin = self.root / "bin"
        self.bin.mkdir()

        (self.root / ".github").mkdir()
        (self.root / ".github/pull_request_template.md").write_bytes(
            (ROOT / ".github/pull_request_template.md").read_bytes(),
        )

        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", MODE="",
                        UPDATE_RUN_URL="https://github.com/owner/repo/actions/runs/42")

        self.project(".")
        self.project("tools/analyzer")

        self.composer = self.bin / "composer"

        self.composer.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if os.environ.get("COMPOSER") != "composer.json":
    print("Unexpected Composer manifest", file=sys.stderr)
    sys.exit(99)
with Path("calls").open("a") as out:
    out.write(json.dumps(args) + "\\n")
project = Path(args[0].split("=", 1)[1])
manifest = project / "composer.json"
lock = project / "composer.lock"
data = json.loads(lock.read_text())
if os.environ["MODE"] == "command-failure":
    print("fixture network error", file=sys.stderr)
    sys.exit(7)
if "outdated" in args:
    if os.environ["MODE"] == "invalid-json":
        print("{")
    elif os.environ["MODE"] == "invalid-inventory":
        print(json.dumps({"installed": []}))
    elif os.environ["MODE"] == "duplicate-package":
        package = data["packages"][0]
        item = {"name": package["name"], "version": package["version"], "latest": "2.0.0"}
        print(json.dumps({"locked": [item, item]}))
    elif os.environ["MODE"] == "invalid-latest":
        print(json.dumps({"locked": [{"name": "vendor/package", "latest": 2}]}))
    else:
        items = []
        if os.environ["MODE"] != "clean":
            package = data["packages"][0]
            latest = "2.0.0"
            if "--minor-only" in args:
                latest = "1.4.0"
            elif "--patch-only" in args:
                latest = "1.2.4"
            items.append({"name": package["name"], "version": package["version"], "latest": latest})
            if "--all" in args:
                items.extend({"name": item["name"], "version": item["version"], "latest": item["version"]}
                             for item in data["packages"][1:])
        print(json.dumps({"locked": items}))
elif "require" in args:
    payload = json.loads(manifest.read_text())
    section = "require-dev" if "--dev" in args else "require"
    payload[section]["vendor/package"] = "1.2.4" if os.environ["MODE"] == "symfony" else "1.4.0"
    manifest.write_text(json.dumps(payload))
elif "update" in args:
    if os.environ["MODE"] != "clean":
        data["packages"][0]["version"] = {
            "major": "2.0.0", "downgrade": "1.0.0", "unstable": "1.5.0-beta1"
        }.get(os.environ["MODE"], "1.2.4" if os.environ["MODE"] == "symfony" else "1.4.0")
    if os.environ["MODE"] == "transitive-major":
        data["packages"][1]["version"] = "3.0.0"
    lock.write_text(json.dumps(data))
elif "validate" in args or "audit" in args:
    if os.environ["MODE"] == "audit-failure" and "audit" in args:
        sys.exit(1)
else:
    sys.exit(99)
""")
        self.composer.chmod(0o755)

    def project(self, name, section="require", constraint="1.2.3"):
        directory = self.root / name

        directory.mkdir(parents=True, exist_ok=True)
        (directory / "composer.json").write_text(json.dumps({
            section: {"vendor/package": constraint, "php": "^8.5.13", "ext-json": "*"},
        }))
        (directory / "composer.lock").write_text(json.dumps({
            "packages": [{"name": "vendor/package", "version": "1.2.3"},
                         {"name": "vendor/transitive", "version": "2.1.0"}],
            "packages-dev": [],
        }))

    def run_helper(self, mode, **environment):
        return subprocess.run(
            ["python3", str(HELPER), mode], cwd=self.root, env=dict(self.env, **environment),
            capture_output=True, text=True, check=False, timeout=30,
        )

    def discover(self, **environment):
        result = self.run_helper("discover", **environment)

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exact_pins_minor_updates_major_inventory_and_tool_order(self):
        self.discover()

        discovery = [
            json.loads(line) for line in (self.root / "calls").read_text().splitlines()
            if "outdated" in json.loads(line)
        ]

        self.assertEqual(len(discovery), 6)
        self.assertTrue(all("--locked" in args and "--format=json" in args for args in discovery))
        self.assertEqual(sum("--all" in args for args in discovery), 2)
        self.assertEqual(sum("--minor-only" in args for args in discovery), 2)
        self.assertEqual(sum("--patch-only" in args for args in discovery), 2)
        self.assertTrue(all(("--ignore-platform-reqs" in args) == ("--all" in args) for args in discovery))

        majors = json.loads((self.reports / "majors.json").read_text())

        self.assertEqual({entry["project"] for entry in majors}, {".", "tools/analyzer"})
        self.assertTrue(all(entry["latest"] == "2.0.0" for entry in majors))

        original_root = (self.root / "composer.lock").read_text()

        result = self.run_helper("tools")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "composer.lock").read_text(), original_root)

        result = self.run_helper("application")

        self.assertEqual(result.returncode, 0, result.stderr)

        result = self.run_helper("report")

        self.assertEqual(result.returncode, 0, result.stderr)

        body = (self.reports / "pr.md").read_text()

        self.assertIn("1.2.3 -> 1.4.0", body)
        self.assertIn("2 changed package entries across 2 Composer projects", body)
        self.assertIn("<summary>Application: 1 changed (1 direct, 0 transitive)</summary>", body)
        self.assertIn("<summary>Tools: tools/analyzer: 1 changed (1 direct, 0 transitive)</summary>", body)
        self.assertIn("await normal PR CI", body)
        self.assertIn("passed inside the development", body)
        self.assertIn("**Before merging:**", body)

        for line in (ROOT / ".github/pull_request_template.md").read_text().splitlines():
            if line.startswith("#") or line.startswith("* ["):
                self.assertIn(line, body)

        calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
        updates = [args for args in calls if "update" in args]

        self.assertTrue(all("--ignore-platform-reqs" not in args for args in updates))
        self.assertTrue(all("--no-install" in args for args in updates))
        self.assertTrue(all("--no-plugins" in args and "--no-scripts" in args for args in calls))
        self.assertTrue(all("vendor/transitive:>=2.1.0 <3.0.0" in args for args in updates))

        manifest = json.loads((self.root / "composer.json").read_text())

        self.assertEqual(manifest["require"]["php"], "^8.5.13")
        self.assertEqual(manifest["require"]["ext-json"], "*")

    def test_inherited_manifest_override_cannot_redirect_updates_to_scripts(self):
        executable = self.root / "maintenance.sh"
        original = b"#!/bin/sh\nexit 0\n"

        executable.write_bytes(original)
        self.discover(COMPOSER=str(executable))

        result = self.run_helper("application", COMPOSER=str(executable))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(executable.read_bytes(), original)
        self.assertEqual(
            json.loads((self.root / "composer.lock").read_text())["packages"][0]["version"],
            "1.4.0",
        )

    def test_symlinked_package_files_and_tool_directories_block_before_composer(self):
        for name in (
            "composer.json", "composer.lock",
            "tools/analyzer/composer.json", "tools/analyzer/composer.lock",
            "tools/analyzer", "tools",
        ):
            with self.subTest(path=name):
                path = self.root / name
                saved = self.root / "saved-input"

                path.rename(saved)
                path.symlink_to(saved, target_is_directory=saved.is_dir())

                try:
                    result = self.run_helper("application")

                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Symlinked Composer inputs", result.stderr)
                    self.assertFalse((self.root / "calls").exists())
                finally:
                    path.unlink()
                    saved.rename(path)

    def test_report_distinguishes_direct_transitive_added_removed_and_metadata_changes(self):
        for project, changes in (
            (".", [
                {"name": "vendor/direct", "before": "1.0.0", "after": "1.1.0", "direct": True},
                {"name": "vendor/metadata", "before": "dev-latest", "after": "dev-latest", "direct": False},
                {"name": "vendor/new", "before": None, "after": "2.0.0", "direct": False},
                {"name": "vendor/old", "before": "1.0.0", "after": None, "direct": False},
            ]),
            ("tools/analyzer", []),
        ):
            identifier = hashlib.sha256(project.encode()).hexdigest()

            (self.reports / f"changes-{identifier}.json").write_text(json.dumps(changes))

        result = self.run_helper("report")

        self.assertEqual(result.returncode, 0, result.stderr)

        body = (self.reports / "pr.md").read_text()

        self.assertIn("4 changed package entries across 1 Composer project", body)
        self.assertIn("1 direct, 3 transitive", body)
        self.assertIn("`vendor/direct`: 1.0.0 -> 1.1.0", body)
        self.assertIn("`vendor/metadata`: dev-latest (lock metadata or reference changed)", body)
        self.assertIn("`vendor/new`: added 2.0.0", body)
        self.assertIn("`vendor/old`: removed 1.0.0", body)
        self.assertNotIn("Tools: tools/analyzer", body)
        self.assertNotIn("includes lock metadata changes", body)

        (self.reports / f"changes-{hashlib.sha256(b'tools/analyzer').hexdigest()}.json").unlink()

        self.assertNotEqual(self.run_helper("report").returncode, 0)

    def test_existing_range_constraints_and_dev_sections_are_preserved(self):
        self.project(".", "require-dev", "^1.2")
        self.discover()

        result = self.run_helper("application")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads((self.root / "composer.json").read_text())["require-dev"]["vendor/package"], "^1.2")
        self.assertNotIn('"require"', (self.root / "calls").read_text())

    def test_exact_dev_pin_retains_its_section(self):
        self.project(".", "require-dev")
        self.discover()
        result = self.run_helper("application")

        self.assertEqual(result.returncode, 0, result.stderr)

        manifest = json.loads((self.root / "composer.json").read_text())

        self.assertNotIn("require", manifest)
        self.assertEqual(manifest["require-dev"]["vendor/package"], "1.4.0")
        self.assertIn('"--dev"', (self.root / "calls").read_text())

    def test_symfony_line_caps_direct_and_transitive_framework_components(self):
        for project in (self.root, self.root / "tools/analyzer"):
            manifest = project / "composer.json"
            data = json.loads(manifest.read_text())
            data["require"]["symfony/package"] = data["require"].pop("vendor/package")
            data["extra"] = {"symfony": {"require": "1.2.*"}}

            manifest.write_text(json.dumps(data))

            lock = project / "composer.lock"
            packages = json.loads(lock.read_text().replace("vendor/package", "symfony/package"))

            packages["packages"].append({"name": "symfony/transitive", "version": "1.2.1"})
            lock.write_text(json.dumps(packages))

        self.composer.write_text(self.composer.read_text().replace("vendor/package", "symfony/package"))
        self.discover()

        result = self.run_helper("application", MODE="symfony")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("symfony/package:1.2.4, >=1.2.3 <1.3.0", (self.root / "calls").read_text())
        self.assertIn("symfony/transitive:>=1.2.1 <1.3.0", (self.root / "calls").read_text())
        self.assertEqual(json.loads((self.root / "composer.json").read_text())["require"]["symfony/package"], "1.2.4")

    def test_major_transitive_major_prerelease_downgrade_and_audit_failures_block(self):
        for mode in ("major", "transitive-major", "unstable", "downgrade", "audit-failure"):
            with self.subTest(mode=mode):
                self.project(".")
                self.discover()

                result = self.run_helper("application", MODE=mode)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("automation failed", result.stderr)

    def test_invalid_composer_discovery_never_means_no_updates(self):
        for mode in ("invalid-json", "invalid-inventory", "duplicate-package", "invalid-latest", "command-failure"):
            with self.subTest(mode=mode):
                result = self.run_helper("discover", MODE=mode)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Composer package automation failed", result.stderr)

    def test_missing_locks_and_drift_after_discovery_are_blockers(self):
        self.discover()
        self.project(".", constraint="1.0.0")

        result = self.run_helper("application")

        self.assertNotEqual(result.returncode, 0)

        (self.root / "tools/analyzer/composer.lock").unlink()

        result = self.run_helper("discover")

        self.assertNotEqual(result.returncode, 0)

    def test_clean_run_reports_no_changes_without_empty_commits(self):
        self.discover(MODE="clean")

        for phase in ("tools", "application", "report"):
            result = self.run_helper(phase, MODE="clean")

            self.assertEqual(result.returncode, 0, result.stderr)

        self.assertEqual((self.reports / "changes.md").read_text(), "No package updates.")
        self.assertEqual(json.loads((self.reports / "majors.json").read_text()), [])

    def test_major_issue_is_consolidated_reused_and_closed_issues_are_not_mutated(self):
        self.discover()

        marker = "<!-- composer-major-upgrades:" + hashlib.sha256(b"master").hexdigest() + " -->"
        gh = self.bin / "gh"

        gh.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with Path("gh-calls").open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if os.environ.get("GH_FAIL") == "1":
    sys.exit(9)
if "--paginate" in sys.argv:
    print(Path("issue-pages").read_text())
else:
    Path("issue-body").write_text(Path(sys.argv[-1]).read_text())
    print('{"html_url":"https://github.com/owner/repo/issues/9"}')
""")
        gh.chmod(0o755)

        for pages, method in (
            ([[]], "POST"),
            ([[{"number": 9, "body": marker}]], "PATCH"),
            ([[{"number": 4, "body": marker, "pull_request": {}}]], "POST"),
            ([[{"number": 4, "body": "<!-- unrelated -->"}], [{"number": 9, "body": marker}]], "PATCH"),
        ):
            with self.subTest(pages=pages):
                (self.root / "issue-pages").write_text(json.dumps(pages))
                (self.root / "gh-calls").unlink(missing_ok=True)

                result = self.issue_script()

                self.assertEqual(result.returncode, 0, result.stderr)

                calls = (self.root / "gh-calls").read_text()

                self.assertIn(f'"{method}"', calls)
                self.assertIn("state=open", calls)

                body = json.loads((self.root / "issue-body").read_text())["body"]

                self.assertIn("<code>vendor/package</code> in <code>.</code>", body)
                self.assertIn("<code>vendor/package</code> in <code>tools/analyzer</code>", body)
                self.assertIn("not installed automatically", body)
                self.assertIn("Latest discovery:", body)
                self.assertIn("**Review steps:**", body)
                self.assertIn("* [ ] <code>vendor/package</code>", body)

        (self.reports / "majors.json").write_text("[]")
        (self.root / "issue-pages").write_text(json.dumps([[{"number": 9, "body": marker}]]))

        self.assertEqual(self.issue_script().returncode, 0)
        self.assertIn("No outstanding stable", (self.root / "issue-body").read_text())

        (self.root / "issue-pages").write_text(json.dumps([[{"number": 9, "body": marker},
                                                          {"number": 10, "body": marker}]]))

        self.assertNotEqual(self.issue_script().returncode, 0)
        self.assertNotEqual(self.issue_script(GH_FAIL="1").returncode, 0)

    def issue_script(self, **overrides):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/ci/composer-major-issues.sh")], cwd=self.root,
            env=dict(self.env, BASE_BRANCH="master", GH_REPO="owner/repo",
                     GITHUB_STEP_SUMMARY=str(self.root / "summary"), **overrides),
            text=True, capture_output=True, check=False, timeout=10,
        )

    def test_no_major_candidates_does_not_create_issue(self):
        self.discover(MODE="clean")

        gh = self.bin / "gh"

        gh.write_text('#!/bin/sh\n[ "$2" = "--paginate" ] || exit 99\nprintf \'[[]]\'\n')
        gh.chmod(0o755)

        result = self.issue_script()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no tracking issue", result.stdout)

    def test_composer_auth_requires_app_or_pat_without_default_token_fallback(self):
        helper = ROOT / "scripts/docker/select-maintenance-pr-auth.sh"
        environment = dict(self.env, APP_CLIENT_ID="", APP_PRIVATE_KEY="", UPDATE_TOKEN="",
                           GITHUB_TOKEN="not-a-valid-maintenance-credential",
                           GITHUB_OUTPUT=str(self.root / "output"))

        for credentials, status, output in (
            ({}, 1, None),
            ({"UPDATE_TOKEN": "fixture-pat"}, 0, "app=false"),
            ({"APP_CLIENT_ID": "fixture-id", "APP_PRIVATE_KEY": "fixture-key"}, 0, "app=true"),
            ({"APP_CLIENT_ID": "fixture-id", "UPDATE_TOKEN": "fixture-pat"}, 1, None),
        ):
            result = subprocess.run(
                ["bash", str(helper), "composer-update"], cwd=self.root,
                env=environment | credentials, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, status, result.stderr)

            if output:
                self.assertIn(output, (self.root / "output").read_text())

    def test_publication_guard_executes_package_allowlist_and_moved_base_checks(self):
        guard = next(item["run"] for item in WORKFLOW["jobs"]["update"]["steps"] if item.get("id") == "details")
        guard = guard.replace("scripts/ci/package-maintenance.sh", str(PHASES))
        git = self.bin / "git"

        git.write_text("""#!/usr/bin/env python3
import os, sys
if sys.argv[1] == "diff":
    for path in os.environ["CHANGED_PATHS"].splitlines():
        sys.stdout.write(path + "\\0")
elif sys.argv[1] == "ls-remote":
    print(os.environ["REMOTE_SHA"] + "\\trefs/heads/master")
elif sys.argv[1] == "ls-files":
    pass
else:
    sys.exit(99)
""")
        git.chmod(0o755)
        environment = dict(self.env, BASE_BRANCH="master", SOURCE_SHA="abc",
                           REMOTE_SHA="abc", GITHUB_OUTPUT=str(self.root / "output"))

        for changed, remote, status in (
            ("composer.json\ncomposer.lock\ntools/analyzer/composer.lock", "abc", 0),
            ("README.md", "abc", 1),
            ("symfony.lock", "abc", 1),
            ("scripts/checks/workflow-validators.json", "abc", 1),
            ("tools/nested/project/composer.lock", "abc", 1),
            ("Dockerfile", "abc", 1),
            ("composer.lock", "new-base", 1),
            ("", "abc", 0),
        ):
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", guard], cwd=self.root,
                env=environment | {"CHANGED_PATHS": changed, "REMOTE_SHA": remote},
                text=True, capture_output=True, check=False, timeout=10,
            )

            self.assertEqual(result.returncode, status, result.stdout + result.stderr)

    def test_publication_guard_covers_real_git_layers_and_both_rename_paths(self):
        cases = [
            ("scripts/fixture.sh", state, False)
            for state in (
                "unstaged", "staged", "committed", "untracked",
                "deleted", "staged-deletion", "committed-deletion",
                "staged-reverted-worktree", "committed-reverted-worktree",
                "committed-reverted-index", "rename-in", "rename-out",
            )
        ] + [
            (path, "untracked", False) for path in (
                "scripts/fixture.py", "scripts/fixture.js", "scripts/fixture.fish",
                "scripts/extensionless", "scripts/with spaces.sh", "scripts/with\nnewline.py",
                "-fixture.sh",
                ".github/workflows/check.yml", "scripts/checks/workflow-validators.json",
                "tools/nested/project/composer.lock",
            )
        ] + [
            ("composer.lock", "unstaged", True),
            ("composer.json", "staged", True),
            ("tools/analyzer/composer.lock", "committed", True),
            ("tools/new tool/composer.json", "untracked", True),
            ("composer.lock", "deleted", False),
            ("composer.json", "symlink", False),
            ("tools/analyzer/composer.lock", "symlink-parent", False),
            ("Dockerfile", "unstaged", None),
            ("vendor/ignored.py", "untracked", True),
            ("composer.lock", "clean", True),
        ]

        for mode in ("composer", "cve"):
            for name, state, expected in cases:
                with self.subTest(mode=mode, path=name, state=state):
                    with tempfile.TemporaryDirectory(prefix="maintenance-guard-") as directory:
                        root = Path(directory)

                        def git(*args):
                            return subprocess.run(
                                ["git", *args], cwd=root, env=self.env, text=True,
                                capture_output=True, check=True, timeout=10,
                            ).stdout.strip()

                        for path in (
                            "composer.json", "composer.lock", "Dockerfile",
                            "tools/analyzer/composer.json", "tools/analyzer/composer.lock",
                            *([name] if state != "untracked" else []),
                        ):
                            destination = root / path

                            destination.parent.mkdir(parents=True, exist_ok=True)
                            destination.write_text("original\n")

                        (root / ".gitignore").write_text("/build/\n/vendor/\n")
                        git("init", "--quiet", "--initial-branch=master")
                        git("config", "user.name", "Fixture")
                        git("config", "user.email", "fixture@example.com")
                        git("config", "commit.gpgsign", "false")
                        git("config", "core.hooksPath", "/dev/null")
                        git("add", ".")
                        git("commit", "--quiet", "-m", "base")

                        source = git("rev-parse", "HEAD")

                        git("remote", "add", "origin", str(root))
                        git("checkout", "--quiet", "--detach")

                        path = root / name

                        if state in ("rename-in", "rename-out"):
                            old, new = (
                                (path, root / "tools/new/composer.json") if state == "rename-in"
                                else (root / "composer.json", root / "scripts/renamed.sh")
                            )

                            new.parent.mkdir(parents=True, exist_ok=True)
                            old.rename(new)
                            git("add", "-A")
                        elif state == "symlink":
                            path.unlink()
                            path.symlink_to(root / "composer.lock")
                        elif state == "symlink-parent":
                            parent = path.parent
                            saved = root / "build/saved-tool"

                            saved.parent.mkdir(parents=True, exist_ok=True)
                            parent.rename(saved)
                            parent.symlink_to(saved, target_is_directory=True)
                        elif "deletion" in state or state == "deleted":
                            path.unlink()
                        elif state != "clean":
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_text("changed\n")

                        if state.startswith(("staged", "committed")):
                            git("add", "--", name)

                            if state.startswith("committed"):
                                git("commit", "--quiet", "-m", "maintenance")

                            if "reverted" in state:
                                path.write_text("original\n")

                                if state.endswith("index"):
                                    git("add", "--", name)

                        reports = root / f"build/{'composer-updates' if mode == 'composer' else 'cve-remediation'}"

                        reports.mkdir(parents=True, exist_ok=True)

                        output = root / "build/output"

                        result = subprocess.run(
                            ["bash", str(PHASES), mode, "verify"], cwd=root,
                            env=dict(self.env, SOURCE_SHA=source, BASE_BRANCH="master",
                                     GITHUB_OUTPUT=str(output)),
                            text=True, capture_output=True, check=False, timeout=10,
                        )

                        success = mode == "cve" if expected is None else expected

                        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

                        if not success:
                            self.assertIn("::error::", result.stderr)
                            self.assertFalse(output.exists())

    def test_publication_inventory_failures_never_reach_remote_check_or_branch_output(self):
        git = self.bin / "git"
        git.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with Path("git-calls").open("a") as out:
    out.write(json.dumps(args) + "\\n")
if args[0] == "ls-remote":
    print("unexpected remote check", file=sys.stderr)
    sys.exit(99)
layer = "untracked" if args[0] == "ls-files" else (
    "staged" if "--cached" in args else "committed" if "HEAD" in args else "unstaged"
)
if layer == os.environ["FAIL_LAYER"]:
    print("fixture inventory failure", file=sys.stderr)
    sys.exit(7)
""")
        git.chmod(0o755)

        for layer in ("committed", "staged", "unstaged", "untracked"):
            for mode in ("composer", "cve"):
                with self.subTest(layer=layer, mode=mode):
                    (self.root / "build/cve-remediation").mkdir(exist_ok=True)

                    result = self.run_phase(
                        mode, "verify", SOURCE_SHA="abc", BASE_BRANCH="master",
                        FAIL_LAYER=layer, GITHUB_OUTPUT=str(self.root / "output"),
                    )

                    self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
                    self.assertIn("fixture inventory failure", result.stderr)
                    self.assertNotIn("unexpected remote check", result.stderr)
                    self.assertFalse((self.root / "output").exists())

    def test_workflow_schedule_permissions_scope_and_phase_order(self):
        self.assertEqual(set(WORKFLOW[True]), {"schedule", "workflow_dispatch", "workflow_run"})
        self.assertEqual(WORKFLOW[True]["schedule"], [
            {"cron": "43 5 * * *"},
            {"cron": "43 17 * * *"},
        ])

        job = WORKFLOW["jobs"]["update"]

        self.assertEqual(job["permissions"], {"contents": "read", "issues": "write"})

        steps = job["steps"]
        names = [item["name"] for item in steps]
        checkout = next(item for item in steps if item["name"] == "Check out the selected branch")

        self.assertEqual(
            checkout["with"]["ref"],
            "${{ github.event_name == 'workflow_run' && github.event.repository.default_branch || github.ref_name }}",
        )
        self.assertFalse(checkout["with"]["persist-credentials"])

        check = next(item for item in steps if item["name"] == "Verify the selected commit")

        self.assertEqual(check["env"]["SOURCE_SHA"], "${{ github.sha }}")
        self.assertEqual(check["run"], "bash scripts/ci/package-maintenance.sh composer check-source")
        self.assertLess(names.index("Verify the selected commit"), names.index("Select Composer PR authentication"))

        discovery = next(
            item for item in steps if item["name"] == "Discover and plan updates directly with Composer"
        )

        self.assertEqual(discovery["run"], "bash scripts/ci/package-maintenance.sh composer discover")
        self.assertEqual(discovery["id"], "plan")
        self.assertFalse(any("Install dependency checker" in name for name in names))
        self.assertLess(names.index("Commit tool updates separately"),
                        names.index("Update and validate application packages"))

        pr = next(item for item in steps if item.get("id") == "pull-request")

        self.assertNotIn("github.token", pr["with"]["token"])
        self.assertEqual(set(pr["with"]["add-paths"].split()), {
            "composer.json", "composer.lock", "tools/*/composer.json", "tools/*/composer.lock",
        })
        self.assertIn("steps.details.outputs.branch", pr["with"]["branch"])
        self.assertEqual(next(item["run"] for item in steps if item["name"] == "Commit tool updates separately"),
                         "bash scripts/ci/package-maintenance.sh composer commit-tools")

        for path in (".github/workflows/composer-updates.yml", ".github/workflows/cve-remediation.yml"):
            workflow = yaml.safe_load((ROOT / path).read_text())

            for job in workflow["jobs"].values():
                for item in job["steps"]:
                    self.assertNotIn("\n", item.get("run", ""), item["name"])

    def test_branch_checkout_preserves_tool_commit_and_rejects_moved_source(self):
        def git(*args):
            return subprocess.run(
                ["git", *args], cwd=self.root, env=self.env, text=True,
                capture_output=True, check=True, timeout=10,
            ).stdout.strip()

        git("init", "-b", "master")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.com")
        git("add", "composer.json", "composer.lock", "tools/analyzer/composer.json", "tools/analyzer/composer.lock")
        git("commit", "-m", "base")

        source = git("rev-parse", "HEAD")

        git("update-ref", "refs/remotes/origin/master", source)

        self.assertEqual(self.run_phase("composer", "check-source", SOURCE_SHA=source).returncode, 0)
        self.assertNotEqual(self.run_phase("composer", "check-source", SOURCE_SHA="moved").returncode, 0)
        self.assertEqual(self.run_phase("cve", "check-source", SOURCE_SHA=source).returncode, 2)

        (self.root / "tools/analyzer/composer.lock").write_text('{"packages": []}')

        result = self.run_phase("composer", "commit-tools")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git("symbolic-ref", "--short", "HEAD"), "master")
        self.assertEqual(git("rev-list", "--count", "origin/master..HEAD"), "1")
        self.assertEqual(git("diff", "--name-only", "origin/master", "HEAD"), "tools/analyzer/composer.lock")

    def run_phase(self, mode, phase, **environment):
        return subprocess.run(
            ["bash", str(PHASES), mode, phase], cwd=self.root, env=self.env | environment,
            text=True, capture_output=True, check=False, timeout=10,
        )

    def mock_docker(self):
        docker = self.bin / "docker"

        docker.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with Path("docker-calls").open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if os.environ.get("DOCKER_FAIL") == "1":
    sys.exit(7)
print('{"projects":[]}')
""")
        docker.chmod(0o755)

    def test_extracted_discovery_runs_updater_in_container_and_stops_on_failure(self):
        self.mock_docker()

        result = self.run_phase("composer", "discover")

        self.assertEqual(result.returncode, 0, result.stderr)

        calls = [json.loads(line) for line in (self.root / "docker-calls").read_text().splitlines()]

        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0],
            [
                "compose", "-f", "compose.yaml", "-f", "docker/ci-compose.yaml", "exec", "-T",
                "-e", "COMPOSER_HOME=/tmp/composer", "-e", "COMPOSER=composer.json", "php",
                "python3", "scripts/checks/update-composer-packages.py", "discover",
            ],
        )

        (self.root / "docker-calls").unlink()

        result = self.run_phase("composer", "discover", DOCKER_FAIL="1")

        self.assertEqual(result.returncode, 7)
        self.assertEqual(len((self.root / "docker-calls").read_text().splitlines()), 1)

    def test_extracted_container_phases_preserve_commands_and_environment(self):
        self.mock_docker()

        for mode, phase, suffix in (
            ("composer", "discover", ["python3", "scripts/checks/update-composer-packages.py", "discover"]),
            ("composer", "tools", ["python3", "scripts/checks/update-composer-packages.py", "tools"]),
            ("composer", "application", ["python3", "scripts/checks/update-composer-packages.py", "application"]),
            ("composer", "prepare", ["python3", "scripts/checks/update-composer-packages.py", "report"]),
            ("cve", "tools", ["python3", "scripts/docker/cve-remediation.py", "update-tools"]),
            ("cve", "application", ["python3", "scripts/docker/cve-remediation.py", "update-application"]),
            ("cve", "prepare", ["python3", "scripts/docker/cve-remediation.py", "prepare"]),
        ):
            with self.subTest(mode=mode, phase=phase):
                result = self.run_phase(mode, phase)

                self.assertEqual(result.returncode, 0, result.stderr)

                call = json.loads((self.root / "docker-calls").read_text().splitlines()[-1])

                self.assertEqual(call[-len(suffix):], suffix)

                if phase != "prepare" or mode == "cve":
                    self.assertIn("COMPOSER=composer.json", call)

                if phase == "prepare":
                    self.assertIn("UPDATE_RUN_URL" if mode == "composer" else "SOURCE_RUN_URL", call)
                    if mode == "cve":
                        self.assertIn("SOURCE_RUN_KIND", call)
                        self.assertIn("PREPARATION_RUN_URL", call)

                result = self.run_phase(mode, phase, DOCKER_FAIL="1")

                self.assertEqual(result.returncode, 7)

        for mode, phase in (("bad", "tools"), ("cve", "discover"), ("composer", "install"),
                            ("composer", "plan"), ("composer", "bad")):
            self.assertEqual(self.run_phase(mode, phase).returncode, 2)

    def test_extracted_commit_phase_limits_paths_skips_empty_and_propagates_errors(self):
        git = self.bin / "git"
        git.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with Path("git-calls").open("a") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "add":
    sys.exit(int(os.environ.get("ADD_STATUS", "0")))
if sys.argv[1] == "diff":
    sys.exit(int(os.environ.get("DIFF_STATUS", "0")))
if "commit" in sys.argv:
    sys.exit(int(os.environ.get("COMMIT_STATUS", "0")))
sys.exit(99)
""")
        git.chmod(0o755)

        for mode in ("composer", "cve"):
            for diff, add, commit, expected in (("0", "0", "0", 0), ("1", "0", "0", 0),
                                                 ("1", "7", "0", 7), ("1", "0", "7", 7)):
                (self.root / "git-calls").unlink(missing_ok=True)

                result = self.run_phase(mode, "commit-tools", DIFF_STATUS=diff, ADD_STATUS=add, COMMIT_STATUS=commit)

                self.assertEqual(result.returncode, expected, result.stderr)

                calls = [json.loads(line) for line in (self.root / "git-calls").read_text().splitlines()]

                self.assertEqual(calls[0], ["add", "--", "tools/*/composer.json", "tools/*/composer.lock"])
                self.assertEqual(any("commit" in call for call in calls), diff == "1" and add == "0")

                if len(calls) == 3:
                    self.assertIn("Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>", calls[2])
                    self.assertIn("Chore(deps):" if mode == "composer" else "Fix(deps):", " ".join(calls[2]))

    def test_extracted_overviews_preserve_success_no_changes_and_failure_reporting(self):
        summary = self.root / "summary"

        for mode in ("composer", "cve"):
            for status, url in (("success", "https://github.com/owner/repo/pull/42"),
                                ("success", ""), ("failure", ""),
                                ("failure", "https://github.com/owner/repo/pull/42")):
                if mode == "composer" and status == "failure" and url:
                    continue

                summary.unlink(missing_ok=True)

                result = self.run_phase(
                    mode, "overview", GITHUB_STEP_SUMMARY=str(summary), RESULT=status,
                    PRIOR_STATUS=status, SOURCE_URL="https://github.com/owner/repo/actions/runs/42",
                    PR_URL=url, BOOTSTRAP="success", PR_OUTCOME=status, EVENT_NAME="workflow_dispatch",
                    OVERVIEW_TITLE="Composer package maintenance",
                )

                self.assertEqual(result.returncode, 0, result.stderr)

                body = summary.read_text()

                if url:
                    self.assertIn(url, body)

                if mode == "cve":
                    self.assertIn(f"Result: **{status}**", body)
                    self.assertIn("Final validation awaits PR CI." if url else
                                  "completed without a PR URL" if status == "success" else "No verified fix", body)
                    if status == "failure" and url:
                        self.assertIn("did not complete successfully", body)
                else:
                    self.assertIn("Final validation awaits normal PR CI.", body)
                    if url:
                        self.assertIn("Review the [package update PR]", body)
                    elif status == "success":
                        self.assertIn("returned no PR URL", body)
                    else:
                        self.assertIn("No PR publication is confirmed", body)

    def test_real_composer_solver_keeps_transitive_majors_bounded(self):
        """Use a local package repository to verify real --with solver semantics."""
        actual = shutil.which("composer", path=os.environ["PATH"])

        self.assertIsNotNone(actual)
        assert actual is not None

        project = self.root / "local"

        project.mkdir()

        candidates = [
            {"name": "vendor/package", "version": item, "type": "metapackage",
             "require": {"vendor/transitive": ">=1.0 <3.0"}}
            for item in ("1.0.0", "1.2.0", "2.0.0")
        ] + [
            {"name": "vendor/transitive", "version": item, "type": "metapackage"}
            for item in ("1.0.0", "1.3.0", "2.0.0")
        ]
        manifest = {"name": "fixture/project", "require": {"vendor/package": "1.0.0"},
                    "repositories": [{"packagist.org": False}, {"type": "package", "package": candidates}]}
        path = project / "composer.json"

        path.write_text(json.dumps(manifest))

        environment = dict(os.environ, COMPOSER_DISABLE_NETWORK="1", XDEBUG_MODE="off")

        def solve(*arguments):
            return subprocess.run(
                [actual, f"--working-dir={project}", "--no-interaction", "--no-plugins", "--no-scripts",
                 "update", "--no-install", *arguments],
                env=environment, capture_output=True, text=True, check=False, timeout=30,
            )

        result = solve("--with", "vendor/transitive:1.0.0")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        for requirement in ("1.2.0", "~1.0", "~1.0.0", "^1.0 || ^2.0", "1.0 - 2.0"):
            manifest["require"]["vendor/package"] = requirement
            path.write_text(json.dumps(manifest))

            constraint = " || ".join(f"{part.strip()}, >=1.0.0 <2.0.0" for part in requirement.split("||"))

            result = solve("--with", f"vendor/package:{constraint}",
                           "--with", "vendor/transitive:>=1.0.0 <2.0.0",
                           "--with-all-dependencies", "--prefer-stable")

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            versions = {item["name"]: item["version"] for item in json.loads(
                (project / "composer.lock").read_text(),
            )["packages"]}

            self.assertEqual(versions, {
                "vendor/package": "1.0.0" if requirement == "~1.0.0" else "1.2.0",
                "vendor/transitive": "1.3.0",
            })


class RecipeUpdatesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("recipe_updates", ROOT / "scripts/ci/recipe-updates.py")
        assert spec is not None and spec.loader is not None
        cls.module = importlib.util.module_from_spec(spec)

        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(cls.module)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="recipe-updates-")
        self.addCleanup(self.directory.cleanup)
        previous = Path.cwd()
        os.chdir(self.directory.name)
        self.addCleanup(os.chdir, previous)
        Path("config").mkdir()
        Path("config/example.yaml").write_text("original\n")
        self.data = {
            "name": "vendor/package",
            "old_ref": "a" * 40,
            "new_ref": "b" * 40,
            "paths": [{"path": "config/example.yaml", "old_present": True}],
            "copy_from_package": [],
        }

    def test_discovery_accepts_expected_flex_status_and_rejects_errors(self):
        output = "\n  Outdated recipes.\n\n * vendor/package (update available)\n" \
                 " * vendor/uninstalled (recipe not installed)\n"

        with mock.patch.object(self.module, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1, output, "")
            self.assertEqual(self.module.discover(), ["vendor/package"])
            self.assertEqual(self.module.discover(include_missing=True), ["vendor/package", "vendor/uninstalled"])
            run.return_value = subprocess.CompletedProcess([], 1, "network failed", "")
            with self.assertRaises(RuntimeError):
                self.module.discover()
            run.return_value = subprocess.CompletedProcess([], 1, output, "network warning")
            with self.assertRaises(RuntimeError):
                self.module.discover()
            run.return_value = subprocess.CompletedProcess([], 0, "", "")
            self.assertEqual(self.module.discover(), [])

    def test_current_recipe_verification_requires_matching_upstream_and_base(self):
        baseline = "a" * 40
        data = {"name": "vendor/package", "old_ref": baseline, "new_ref": baseline}
        with (
            mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
            mock.patch.object(self.module, "run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(data), "")
            self.module.check_current("vendor/package", baseline)
            self.assertEqual(self.module.current_recipe_state("vendor/package", baseline), "current")

            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(dict(data, new_ref="b" * 40)), "")
            self.assertEqual(self.module.current_recipe_state("vendor/package", baseline), "outdated")

            for changed in (
                dict(data, old_ref="b" * 40),
                dict(data, new_ref="b" * 40),
                dict(data, new_ref="invalid"),
                dict(data, name="vendor/other"),
            ):
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(changed), "")
                with self.subTest(data=changed), self.assertRaises(RuntimeError):
                    self.module.check_current("vendor/package", baseline)

            for returncode, output, error in ((1, "", "failed"), (0, json.dumps(data), "warning")):
                run.return_value = subprocess.CompletedProcess([], returncode, output, error)
                with self.subTest(returncode=returncode), self.assertRaises(RuntimeError):
                    self.module.check_current("vendor/package", baseline)

    def test_current_state_cli_distinguishes_outdated_from_failed_verification(self):
        for state in ("current", "outdated"):
            with (
                self.subTest(state=state),
                mock.patch.object(sys, "argv", ["recipe-updates.py", "--current-state", "vendor/package", "a" * 40]),
                mock.patch.object(self.module, "current_recipe_state", return_value=state),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                self.assertEqual(self.module.main(), 0)
                self.assertEqual(stdout.getvalue(), state + "\n")

        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--current-state", "vendor/package", "a" * 40]),
            mock.patch.object(self.module, "current_recipe_state", side_effect=RuntimeError("verification failed")),
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertIn("verification failed", stderr.getvalue())

    def test_inspection_blocks_ignored_missing_protected_and_copied_paths(self):
        def result(*args, **kwargs):
            if args[0] == "php":
                return subprocess.CompletedProcess(args, 0, json.dumps(self.data), "")
            if args[1] == "ls-files":
                return subprocess.CompletedProcess(args, 0, "", "")
            return subprocess.CompletedProcess(args, 1, "", "")

        with mock.patch.object(self.module, "run", side_effect=result):
            _, paths = self.module.inspect("vendor/package", Path("/tmp/composer.phar"))
            self.assertEqual(paths, {"config/example.yaml"})

            for path in (".github/workflows/test.yml", "AGENTS.md", "config/../src/a.php", "secrets/key"):
                self.data["paths"][0]["path"] = path
                with self.subTest(path=path), self.assertRaises(RuntimeError):
                    self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

            self.data["paths"][0]["path"] = "config/missing.yaml"
            with self.assertRaisesRegex(RuntimeError, "absent"):
                self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

            self.data["copy_from_package"] = {"source": "target"}
            with self.assertRaisesRegex(RuntimeError, "copies package"):
                self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

        self.data["copy_from_package"] = []
        self.data["paths"][0]["path"] = "config/example.yaml"

        def ignored(*args, **kwargs):
            if args[0] == "php":
                return subprocess.CompletedProcess(args, 0, json.dumps(self.data), "")
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(self.module, "run", side_effect=ignored):
            with self.assertRaisesRegex(RuntimeError, "ignored"):
                self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

        def untracked(*args, **kwargs):
            if args[0] == "php":
                return subprocess.CompletedProcess(args, 0, json.dumps(self.data), "")
            return subprocess.CompletedProcess(args, 1, "", "")

        with mock.patch.object(self.module, "run", side_effect=untracked):
            with self.assertRaisesRegex(RuntimeError, "untracked"):
                self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

    def test_preflight_conflicts_explain_no_changes_only_in_local_mode(self):
        conflict = self.module.RecipeConflict(
            self.data, "Recipe path requires manual review: 'AGENTS.md'", ["AGENTS.md"],
        )

        for local in (True, False):
            with (
                self.subTest(local=local),
                mock.patch.object(self.module, "inspect", side_effect=conflict),
                mock.patch.object(self.module, "run") as run,
                self.assertRaises(self.module.RecipeConflict) as raised,
            ):
                self.module.update_one("vendor/package", Path("/tmp/composer.phar"), not local)

            run.assert_not_called()
            self.assertEqual(raised.exception.data, self.data)
            self.assertEqual(raised.exception.files, ["AGENTS.md"])
            message = str(raised.exception)

            if local:
                self.assertIn("blocked before applying changes", message)
                self.assertIn("No recipe changes were applied or staged by this attempt.", message)
                self.assertIn("Recipe path requires manual review: 'AGENTS.md'", message)
                self.assertIn("make bash", message)
                self.assertIn("composer recipes vendor/package", message)
                self.assertIn("composer recipes:update vendor/package", message)
                self.assertIn("bypassing the Make preflight guard", message)
            else:
                self.assertIs(raised.exception, conflict)

    def test_local_updates_do_not_inherit_ci_publication_allowlist(self):
        def result(*args, **kwargs):
            if args[0] == "php":
                return subprocess.CompletedProcess(args, 0, json.dumps(self.data), "")
            if args[1] == "ls-files":
                return subprocess.CompletedProcess(args, 0, "", "")
            return subprocess.CompletedProcess(args, 1, "", "")

        with mock.patch.object(self.module, "run", side_effect=result):
            for path in ("phpunit.xml.dist", "AGENTS.md", "composer.json", "Dockerfile",
                         "compose.yaml", ".github/workflows/test.yml", "assets/app.js"):
                with self.subTest(path=path):
                    target = Path(path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("original\n")
                    self.data["paths"] = [{"path": path, "old_present": True}]
                    _, paths = self.module.inspect("vendor/package", Path("/tmp/composer.phar"), local=True)
                    self.assertEqual(paths, {path})

                    with self.assertRaisesRegex(self.module.RecipeConflict, "manual review"):
                        self.module.inspect("vendor/package", Path("/tmp/composer.phar"))

            for path in ("", ".", "/tmp/config.yaml", "./phpunit.xml.dist", "config/../phpunit.xml.dist",
                         ".git/config", "config/.git/hooks/pre-commit", "config/file\nname"):
                self.data["paths"] = [{"path": path, "old_present": False}]

                with self.subTest(path=path), self.assertRaises(self.module.RecipeConflict):
                    self.module.inspect("vendor/package", Path("/tmp/composer.phar"), local=True)

    def test_local_updates_preserve_file_safeguards(self):
        self.data["paths"] = [{"path": "phpunit.xml.dist", "old_present": True}]

        for failure in ("absent", "symlink", "ignored", "untracked"):
            with self.subTest(failure=failure):
                target = Path("phpunit.xml.dist")

                if failure == "symlink":
                    target.symlink_to("config/example.yaml")
                elif failure != "absent":
                    target.write_text("<phpunit/>\n")

                def result(*args, **kwargs):
                    if args[0] == "php":
                        return subprocess.CompletedProcess(args, 0, json.dumps(self.data), "")
                    if args[1] == "check-ignore":
                        return subprocess.CompletedProcess(args, 0 if failure == "ignored" else 1, "", "")
                    if args[1] == "ls-files":
                        return subprocess.CompletedProcess(args, 1 if failure == "untracked" else 0, "", "")
                    raise AssertionError(f"Unexpected command: {args}")

                with (
                    mock.patch.object(self.module, "run", side_effect=result),
                    self.assertRaisesRegex(self.module.RecipeConflict, failure),
                ):
                    self.module.inspect("vendor/package", Path("/tmp/composer.phar"), local=True)

                if target.exists() or target.is_symlink():
                    target.unlink()

    def test_update_passes_local_policy_to_inspection(self):
        self.data["new_ref"] = self.data["old_ref"]

        for include_untracked in (True, False):
            with (
                self.subTest(include_untracked=include_untracked),
                mock.patch.object(self.module, "inspect", return_value=(self.data, set())) as inspect,
                mock.patch.object(self.module, "run") as run,
                mock.patch("builtins.print"),
            ):
                self.module.update_one("vendor/package", Path("/tmp/composer.phar"), include_untracked)

            inspect.assert_called_once_with(
                "vendor/package", Path("/tmp/composer.phar"), local=not include_untracked,
            )
            run.assert_not_called()

    def test_local_update_refuses_dirty_checkout_and_never_commits(self):
        with mock.patch.object(self.module, "checked", return_value=" M config/example.yaml\n"):
            with self.assertRaisesRegex(RuntimeError, "Tracked changes"):
                self.module.update_local("vendor/package")

        with self.assertRaisesRegex(RuntimeError, "vendor/package"):
            self.module.update_local("invalid;command")

        with (
            mock.patch.object(self.module, "update_one", return_value=(self.data, {"symfony.lock"})) as update,
            mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
            mock.patch.object(self.module, "checked", side_effect=["", "M  symfony.lock\0"]) as checked,
            mock.patch("builtins.print"),
        ):
            self.module.update_local("vendor/package")
            self.assertEqual(update.call_args.args[0], "vendor/package")
            self.assertFalse(update.call_args.args[2])
            self.assertEqual(checked.call_args_list, [
                mock.call("git", "status", "--porcelain=v1", "--no-renames", "--untracked-files=no"),
                mock.call("git", "status", "--porcelain=v1", "--no-renames", "--untracked-files=no", "-z"),
            ])

    def test_local_report_lists_each_staged_and_unstaged_status(self):
        status = "A  config/added.yaml\0 D config/deleted.yaml\0MM config/example.yaml\0M  symfony.lock\0"
        output = io.StringIO()

        with (
            mock.patch.object(self.module, "checked", return_value=status),
            mock.patch("sys.stdout", output),
            mock.patch.dict(os.environ, {"COLOR": "never"}),
        ):
            self.module.report_local_changes({
                "config/added.yaml", "config/deleted.yaml", "config/example.yaml", "symfony.lock",
            })

        self.assertEqual(output.getvalue(), (
            "\nChanged files:\n"
            "  added     staged    config/added.yaml\n"
            "  deleted   unstaged  config/deleted.yaml\n"
            "  modified  staged    config/example.yaml\n"
            "  modified  unstaged  config/example.yaml\n"
            "  modified  staged    symfony.lock\n"
        ))

    def test_local_summary_color_and_review_commands(self):
        for color, no_color, highlight in (("always", "", True), ("never", "", False), ("always", "1", False)):
            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch.object(self.module, "checked", side_effect=["", "M  symfony.lock\0"]),
                mock.patch.object(self.module, "update_one", return_value=(self.data, {"symfony.lock"})),
                mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                self.module.update_local("vendor/package")
                prefix, reset = ("\033[34m", "\033[0m") if highlight else ("", "")
                self.assertEqual(stdout.getvalue(), (
                    f"\n{prefix}Changed files:{reset}\n"
                    f"  {prefix}modified{reset}  staged  symfony.lock\n"
                    f"\n{prefix}Review changes:{reset}\n"
                    "  git status\n"
                    "  git diff --cached\n"
                    "  git diff\n"
                    f"\n{prefix}Suggested commit message (after review):{reset}\n"
                    "  Chore(deps): Update vendor/package recipe\n"
                ))

    def test_local_summary_through_output_wrapper(self):
        program = """
import importlib.util
from unittest import mock
import sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recipe_updates", sys.argv[1])
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def update(*args):
    print("Updating recipe: vendor/package", flush=True)
    return {}, {"symfony.lock", "config/example.yaml"}
with (
    mock.patch.object(module, "checked", side_effect=["", "M  symfony.lock\\0A  config/example.yaml\\0"]),
    mock.patch.object(module, "update_one", side_effect=update),
    mock.patch.object(module.shutil, "which", return_value="/usr/bin/composer"),
):
    module.update_local("vendor/package")
"""
        environment = dict(
            os.environ, COLOR="never", NO_COLOR="", PROGRESS="never",
            OUTPUT_COMPACT_TOP_LEVEL="1", OUTPUT_RUN_GROUPED="0", OUTPUT_RUN_TARGET="",
        )
        result = subprocess.run(
            [
                "bash", str(ROOT / "scripts/output/command-output.sh"), "--run", "Update one Symfony recipe",
                sys.executable, str(ROOT / "scripts/output/native-output.py"), "--indent",
                "--compact-status-spacing", sys.executable, "-c", program, str(ROOT / "scripts/ci/recipe-updates.py"),
            ],
            env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout, (
            "[RUN] Update one Symfony recipe\n"
            "  Updating recipe: vendor/package\n"
            "\n"
            "  Changed files:\n"
            "    added     staged  config/example.yaml\n"
            "    modified  staged  symfony.lock\n"
            "\n"
            "  Review changes:\n"
            "    git status\n"
            "    git diff --cached\n"
            "    git diff\n"
            "\n"
            "  Suggested commit message (after review):\n"
            "    Chore(deps): Update vendor/package recipe\n"
            "[OK] Update one Symfony recipe\n"
        ))

    def test_preflight_diagnostic_through_output_wrapper(self):
        program = """
import importlib.util
from pathlib import Path
from unittest import mock
import sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recipe_updates", sys.argv[1])
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
conflict = module.RecipeConflict(
    {"name": "symfony/framework-bundle"},
    "Recipe path requires manual review: 'AGENTS.md'", ["AGENTS.md"],
)
sys.argv = ["recipe-updates.py", "--local", "symfony/framework-bundle"]
with (
    mock.patch.object(module, "ensure_clean_tracked_tree"),
    mock.patch.object(module, "composer_phar", return_value=Path("/tmp/composer.phar")),
    mock.patch.object(module, "inspect", side_effect=conflict),
):
    sys.exit(module.main())
"""
        result = subprocess.run(
            [
                "bash", str(ROOT / "scripts/output/command-output.sh"), "--run", "Update one Symfony recipe",
                sys.executable, "-c", program, str(ROOT / "scripts/ci/recipe-updates.py"),
            ],
            env={**os.environ, "COLOR": "never", "PROGRESS": "never", "OUTPUT_RUN_GROUPED": "0"},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "[FAIL] Recipe update blocked before applying changes: "
            "Recipe path requires manual review: 'AGENTS.md'",
            result.stdout,
        )
        self.assertIn("No recipe changes were applied or staged by this attempt.", result.stdout)
        self.assertIn("  composer recipes symfony/framework-bundle", result.stdout)
        self.assertIn("  composer recipes:update symfony/framework-bundle", result.stdout)
        self.assertNotIn("Changed files:", result.stdout)
        self.assertIn("[FAIL] Update one Symfony recipe", result.stdout)

    def test_local_report_rejects_unexpected_or_changed_status(self):
        for status, expected in (("R  config/new.yaml\0config/old.yaml\0", {"config/new.yaml"}),
                                 ("M  config/example.yaml\0", {"symfony.lock"})):
            with (
                self.subTest(status=status),
                mock.patch.object(self.module, "checked", return_value=status),
                self.assertRaises(RuntimeError),
            ):
                self.module.report_local_changes(expected)

    def test_local_update_output_preserves_details_and_failure_logs(self):
        before = {"vendor/package": {"recipe": {"ref": "a" * 40}}}
        after = {"vendor/package": {"recipe": {"ref": "b" * 40}}}
        lock = Path("symfony.lock")
        log = (
            "\n  Updating recipe for vendor/package...\n\n"
            "  Upstream detail: review configuration\n\n"
            "  Yes! Recipe updated!\n\n"
            "  Run git status or git diff --cached to see the changes.\n"
            "  When you're ready, commit these changes like normal.\n"
        )

        for outcome in ("success", "failure", "warning"):
            lock.write_text(json.dumps(before))
            output = io.StringIO()

            def execute(*args, **kwargs):
                if outcome == "success":
                    lock.write_text(json.dumps(after))
                diagnostic = "\nWARNING: inspect this change\n" if outcome == "warning" else ""
                return subprocess.CompletedProcess(args, int(outcome == "failure"), log, diagnostic)

            with (
                self.subTest(outcome=outcome),
                mock.patch.object(self.module, "inspect", return_value=(self.data, {"config/example.yaml"})),
                mock.patch.object(self.module, "run", side_effect=execute),
                mock.patch.object(self.module, "changes", return_value={"symfony.lock"}),
                mock.patch.object(self.module, "checked", return_value=""),
                mock.patch("sys.stdout", output),
            ):
                if outcome != "success":
                    with self.assertRaisesRegex(RuntimeError, "manual review"):
                        self.module.update_one("vendor/package", Path("/tmp/composer.phar"), False)
                    self.assertIn("Yes! Recipe updated!", output.getvalue())

                    if outcome == "warning":
                        self.assertIn("WARNING: inspect this change", output.getvalue())
                else:
                    self.module.update_one("vendor/package", Path("/tmp/composer.phar"), False)
                    self.assertNotIn("Yes! Recipe updated!", output.getvalue())
                    self.assertNotIn("commit these changes", output.getvalue())

                self.assertIn("Updating recipe: vendor/package", output.getvalue())
                self.assertIn("Upstream detail: review configuration", output.getvalue())

    def test_updating_recipe_name_color_policy(self):
        before = {"vendor/package": {"recipe": {"ref": "a" * 40}}}
        after = {"vendor/package": {"recipe": {"ref": "b" * 40}}}
        lock = Path("symfony.lock")

        for color, no_color, highlight in (("always", "", True), ("never", "", False), ("always", "1", False)):
            lock.write_text(json.dumps(before))

            def execute(*args, **kwargs):
                lock.write_text(json.dumps(after))
                return subprocess.CompletedProcess(args, 0, "", "")

            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch.object(self.module, "inspect", return_value=(self.data, {"config/example.yaml"})),
                mock.patch.object(self.module, "run", side_effect=execute),
                mock.patch.object(self.module, "changes", return_value={"symfony.lock"}),
                mock.patch.object(self.module, "checked", return_value=""),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                self.module.update_one("vendor/package", Path("/tmp/composer.phar"), False)
                prefix, reset = ("\033[34m", "\033[0m") if highlight else ("", "")
                self.assertEqual(stdout.getvalue(), f"Updating recipe: {prefix}vendor/package{reset}\n")

    def test_interactive_selection_updates_only_selected_recipe(self):
        packages = ["vendor/first", "vendor/second"]
        output = io.StringIO()

        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
            mock.patch.object(sys, "stdin", io.StringIO("invalid\n3\n2\n")),
            mock.patch("sys.stdout", output),
            mock.patch.dict(os.environ, {"COLOR": "never"}),
            mock.patch.object(self.module, "checked", return_value=""),
            mock.patch.object(self.module, "discover", return_value=packages),
            mock.patch.object(self.module, "update_local") as update,
        ):
            self.assertEqual(self.module.main(), 0)
            update.assert_called_once_with("vendor/second")

        self.assertIn("[1] vendor/first", output.getvalue())
        self.assertIn("[2] vendor/second", output.getvalue())
        self.assertEqual(output.getvalue().count("Select a recipe by number (1-2, 0 to cancel):"), 3)
        self.assertEqual(output.getvalue().count("Invalid selection"), 2)

    def test_interactive_menu_aligns_and_highlights_numbers(self):
        packages = [f"vendor/package-{index}" for index in range(1, 13)]

        for color, no_color, highlight in (("always", "", True), ("never", "", False), ("always", "1", False)):
            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch.object(sys, "stdin", io.StringIO("0\n")),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
                mock.patch.object(self.module, "discover", return_value=packages),
            ):
                self.assertIsNone(self.module.select_recipe())
                lines = stdout.getvalue().splitlines()
                prefix, reset = ("\033[34m", "\033[0m") if highlight else ("", "")
                self.assertIn(f"   {prefix}[1]{reset} vendor/package-1", lines)
                self.assertIn(f"   {prefix}[9]{reset} vendor/package-9", lines)
                self.assertIn(f"  {prefix}[10]{reset} vendor/package-10", lines)
                self.assertIn(f"  {prefix}[12]{reset} vendor/package-12", lines)
                self.assertIn(f"   {prefix}[0]{reset} Cancel", lines)
                self.assertIn(
                    f"Select a recipe by number ({prefix}1-12{reset}, {prefix}0{reset} to cancel):",
                    lines,
                )

    def test_interactive_no_updates_cancel_and_eof_never_update(self):
        for packages, input_text, expected in (
            ([], "", 0),
            (["vendor/first"], "0\n", 0),
            (["vendor/first"], "", 1),
        ):
            with (
                self.subTest(packages=packages, input_text=input_text),
                mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
                mock.patch.object(sys, "stdin", io.StringIO(input_text)),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
                mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
                mock.patch.object(self.module, "checked", return_value=""),
                mock.patch.object(self.module, "discover", return_value=packages),
                mock.patch.object(self.module, "update_local") as update,
            ):
                self.assertEqual(self.module.main(), expected)
                update.assert_not_called()

                if not packages:
                    self.assertIn("No installed recipes", stdout.getvalue())
                elif expected:
                    self.assertIn("No selection received", stderr.getvalue())
                else:
                    self.assertIn("Select a recipe by number (1, 0 to cancel):", stdout.getvalue())
                    self.assertIn("cancelled", stdout.getvalue())

    def test_explicit_local_recipe_skips_discovery(self):
        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", "vendor/package"]),
            mock.patch.object(self.module, "discover") as discover,
            mock.patch.object(self.module, "update_local") as update,
        ):
            self.assertEqual(self.module.main(), 0)
            discover.assert_not_called()
            update.assert_called_once_with("vendor/package")

    def test_interactive_selection_preserves_dirty_tree_guard(self):
        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
            mock.patch.object(sys, "stdin", io.StringIO("1\n")),
            mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            mock.patch.dict(os.environ, {"COLOR": "never"}),
            mock.patch.object(self.module, "discover", return_value=["vendor/package"]) as discover,
            mock.patch.object(self.module, "checked", return_value=" M config/example.yaml\nR  old -> new\n"),
            mock.patch.object(self.module, "update_one") as update,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertEqual(stderr.getvalue(), (
                "[FAIL] Tracked changes are present; the working tree and index must be clean.\n"
                "\nChanged files:\n"
                "  modified  unstaged  config/example.yaml\n"
                "  renamed   staged    old -> new\n"
                "\nReview changes:\n"
                "  git status\n"
                "\nCommit tracked changes before updating a recipe.\n"
            ))
            self.assertEqual(stdout.getvalue(), "")
            discover.assert_not_called()
            update.assert_not_called()

    def test_interactive_rechecks_tree_after_selection(self):
        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
            mock.patch.object(sys, "stdin", io.StringIO("1\n")),
            mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            mock.patch.dict(os.environ, {"COLOR": "never"}),
            mock.patch.object(self.module, "discover", return_value=["vendor/package"]),
            mock.patch.object(self.module, "checked", side_effect=["", "M  config/example.yaml\n"]),
            mock.patch.object(self.module, "update_one") as update,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertIn("Select a recipe by number", stdout.getvalue())
            self.assertIn("modified  staged  config/example.yaml", stderr.getvalue())
            update.assert_not_called()

    def test_interactive_status_failure_stops_before_discovery(self):
        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(self.module, "checked", side_effect=RuntimeError("Git status failed")),
            mock.patch.object(self.module, "discover") as discover,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertIn("Git status failed", stderr.getvalue())
            discover.assert_not_called()

    def test_dirty_status_reports_conflicts_and_color(self):
        for color, no_color, highlight in (("always", "", True), ("never", "", False), ("always", "1", False)):
            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", "vendor/package"]),
                mock.patch.object(self.module, "checked", return_value="UU config/conflict.yaml\nMM config/example.yaml\n"),
                mock.patch.object(self.module, "update_one") as update,
                mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            ):
                self.assertEqual(self.module.main(), 1)
                blue, reset = ("\033[34m", "\033[0m") if highlight else ("", "")
                self.assertIn(f"{blue}unmerged{reset}  UU        config/conflict.yaml", stderr.getvalue())
                self.assertIn(f"{blue}modified{reset}  staged    config/example.yaml", stderr.getvalue())
                self.assertIn(f"{blue}modified{reset}  unstaged  config/example.yaml", stderr.getvalue())
                update.assert_not_called()

    def test_local_errors_follow_color_policy_and_ci_keeps_annotations(self):
        for color, no_color, label in (
            ("always", "", "\033[31m[FAIL]\033[0m"),
            ("never", "", "[FAIL]"),
            ("always", "1", "[FAIL]"),
        ):
            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", "invalid"]),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            ):
                self.assertEqual(self.module.main(), 1)
                self.assertEqual(stderr.getvalue(), f"{label} Specify a recipe as vendor/package\n")

        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py"]),
            mock.patch.object(self.module, "prepare", side_effect=RuntimeError("CI failure")),
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertEqual(stderr.getvalue(), "::error::CI failure\n")

    def test_interactive_discovery_failure_is_not_an_empty_menu(self):
        with (
            mock.patch.object(sys, "argv", ["recipe-updates.py", "--local", ""]),
            mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(self.module, "checked", return_value=""),
            mock.patch.object(self.module, "discover", side_effect=RuntimeError("discovery failed")),
            mock.patch.object(self.module, "update_local") as update,
        ):
            self.assertEqual(self.module.main(), 1)
            self.assertIn("discovery failed", stderr.getvalue())
            update.assert_not_called()

    def test_missing_recipe_inspection_blocks_overwrites_and_unmodelled_configurators(self):
        data = dict(self.data, old_ref=None, manifest_keys=["copy-from-recipe"],
                    paths=[{"path": "config/new.yaml", "old_present": False}])
        with mock.patch.object(self.module, "run") as run:
            run.side_effect = [
                subprocess.CompletedProcess([], 0, json.dumps(data), ""),
                subprocess.CompletedProcess([], 1, "", ""),
            ]
            self.assertEqual(self.module.inspect("vendor/package", Path("/tmp/composer"), install=True),
                             (data, {"config/new.yaml"}))
            self.assertIn("--install", run.call_args_list[0].args)

        for changed, message in (
            (dict(data, paths=self.data["paths"]), "overwrite an existing file"),
            (dict(data, manifest_keys=["env"]), "manual installation"),
            (dict(data, manifest_keys=["copy-from-package"]), "manual installation"),
        ):
            with self.subTest(data=changed), mock.patch.object(self.module, "run") as run:
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, json.dumps(changed), ""),
                    subprocess.CompletedProcess([], 1, "", ""),
                ]
                with self.assertRaisesRegex(self.module.RecipeConflict, message):
                    self.module.inspect("vendor/package", Path("/tmp/composer"), install=True)

    def test_missing_recipe_installation_verifies_lock_paths_and_warnings(self):
        data = dict(self.data, old_ref=None)
        before = {"vendor/package": {"version": "1.0"}, "vendor/other": {"version": "1.0"}}
        calls = []

        for mode in ("success", "warning", "failure", "unexpected-path", "wrong-ref", "other-lock"):
            Path("symfony.lock").write_text(json.dumps(before))

            def execute(*args, **kwargs):
                calls.append(args)
                after: dict[str, object] = dict(before)
                after["vendor/package"] = {"recipe": {"ref": "b" * 40 if mode != "wrong-ref" else "c" * 40}}
                if mode == "other-lock":
                    after["vendor/other"] = {}
                Path("symfony.lock").write_text(json.dumps(after))
                return subprocess.CompletedProcess(args, 1 if mode == "failure" else 0,
                                                   "warning: skipped" if mode == "warning" else "installed", "")

            with (
                self.subTest(mode=mode),
                mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
                mock.patch.object(self.module, "inspect", return_value=(data, {"config/example.yaml"})),
                mock.patch.object(self.module, "run", side_effect=execute),
                mock.patch.object(self.module, "changes", return_value=(
                    {"composer.json", "symfony.lock"} if mode == "unexpected-path" else {"symfony.lock"}
                )),
                mock.patch.object(self.module, "checked", return_value=""),
                mock.patch("builtins.print"),
            ):
                if mode == "success":
                    self.assertEqual(self.module.install_one("vendor/package", Path("/tmp/composer")),
                                     (data, {"symfony.lock"}))
                else:
                    with self.assertRaises(RuntimeError):
                        self.module.install_one("vendor/package", Path("/tmp/composer"))

        self.assertTrue(all(args[1:3] == ("recipes:install", "vendor/package") for args in calls))
        self.assertTrue(all("--no-scripts" in args for args in calls))
        Path(".env").touch()
        Path(".env.dist").touch()
        Path("symfony.lock").write_text(json.dumps(before))
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
            mock.patch.object(self.module, "inspect", return_value=(data, set())),
            mock.patch.object(self.module, "run") as run,
            self.assertRaisesRegex(self.module.RecipeConflict, "rename"),
        ):
            self.module.install_one("vendor/package", Path("/tmp/composer"))
        run.assert_not_called()
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}),
            mock.patch.object(self.module, "inspect") as inspect,
            self.assertRaisesRegex(RuntimeError, "ephemeral"),
        ):
            self.module.install_one("vendor/package", Path("/tmp/composer"))
        inspect.assert_not_called()

    def test_preparation_commits_only_clean_updates_and_fails_on_warning(self):
        Path(".github").mkdir()
        (Path(".github") / "pull_request_template.md").write_text(
            "# Summary\n\n* Describe the change\n* Explain why it is needed\n\n## Validation\n",
        )
        lock = Path("symfony.lock")
        before = {"vendor/package": {"recipe": {"ref": "a" * 40}}}
        after = {"vendor/package": {"recipe": {"ref": "b" * 40}}}

        for warning in (False, True):
            lock.write_text(json.dumps(before))
            calls = []

            def execute(*args, **kwargs):
                Path("symfony.lock").write_text(json.dumps(after))
                return subprocess.CompletedProcess(args, 0, "NOTE: skipped" if warning else "updated", "")

            def checked(*args):
                calls.append(args)
                if args[:2] == ("git", "clone"):
                    Path(args[-1]).mkdir()
                    (Path(args[-1]) / "symfony.lock").write_text(json.dumps(before))
                return ""

            with (
                mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
                mock.patch.object(self.module, "discover", return_value=["vendor/package"]),
                mock.patch.object(self.module, "inspect", return_value=(self.data, {"config/example.yaml"})),
                mock.patch.object(self.module, "changes", side_effect=[set(), {"symfony.lock"}] if not warning else [set()]),
                mock.patch.object(self.module, "checked", side_effect=checked),
                mock.patch.object(self.module, "run", side_effect=execute),
                mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
                mock.patch("builtins.print"),
            ):
                if warning:
                    with self.assertRaisesRegex(RuntimeError, "manual review"):
                        self.module.prepare()
                    self.assertFalse(any("commit" in call for call in calls))
                else:
                    self.module.prepare()
                    self.assertTrue(any("commit" in call for call in calls))
                    self.assertIn("vendor/package", Path("build/recipe-updates/pr.md").read_text())

    def test_preparation_reports_conflicts_and_continues_with_clean_updates(self):
        Path(".github").mkdir()
        Path(".github/pull_request_template.md").write_text(
            "# Summary\n\n* Describe the change\n* Explain why it is needed\n\n## Validation\n",
        )
        packages = ["vendor/first", "vendor/second", "vendor/third"]
        calls = []

        def checked(*args):
            calls.append(args)
            if args[:2] == ("git", "clone"):
                Path(args[-1]).mkdir()
                (Path(args[-1]) / "symfony.lock").write_text(json.dumps({
                    name: {"recipe": {"ref": "a" * 40}} for name in packages
                }))
            return "a" * 40 if args[:2] == ("git", "rev-parse") else ""

        def update(package, phar, include_untracked):
            data = dict(self.data, name=package)
            if package != "vendor/second":
                raise self.module.RecipeConflict(data, "conflict", ["config/a<&.yaml"])
            return data, {"symfony.lock"}

        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
            mock.patch.object(self.module, "changes", return_value=set()),
            mock.patch.object(self.module, "discover", return_value=packages),
            mock.patch.object(self.module, "update_one", side_effect=update),
            mock.patch.object(self.module, "checked", side_effect=checked),
            mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
            mock.patch("builtins.print"),
        ):
            self.module.prepare()

        conflicts = json.loads(Path("build/recipe-updates/conflicts.json").read_text())
        self.assertEqual([item["name"] for item in conflicts], ["vendor/first", "vendor/third"])
        self.assertEqual(json.loads(Path("build/recipe-updates/outdated.json").read_text()), packages)
        self.assertEqual(conflicts[0]["files"], ["config/a<&.yaml"])
        self.assertEqual(sum("cherry-pick" in call for call in calls), 1)
        body = Path("build/recipe-updates/pr.md").read_text()
        self.assertIn("vendor/second", body)
        self.assertIn("**Conflicted recipes excluded from this PR:**", body)
        self.assertIn("`vendor/first`: <code>config/a&lt;&amp;.yaml</code>", body)

    def test_isolated_git_attempts_import_only_clean_changes(self):
        Path(".github").mkdir()
        Path(".github/pull_request_template.md").write_text("* Describe the change\n* Explain why it is needed\n")
        Path(".gitignore").write_text("/build/\n/vendor/\n")
        Path("vendor").mkdir()
        packages = ["vendor/first", "vendor/second", "vendor/third", "vendor/missing"]
        Path("symfony.lock").write_text(json.dumps({
            name: {"recipe": {"ref": "a" * 40}} for name in packages if name != "vendor/missing"
        }))
        environment = {"GITHUB_ACTIONS": "true", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

        def git(*args):
            return subprocess.run(
                ["git", *args], check=True, capture_output=True, text=True,
                env=dict(os.environ, **environment),
            ).stdout

        git("init", "--quiet")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "--quiet", "-m", "fixture")

        def update(package, phar, include_untracked):
            self.assertTrue(Path("vendor").is_dir())
            self.assertTrue(Path("vendor").is_symlink())
            self.assertEqual(self.module.changes(), set())
            self.assertTrue(include_untracked)
            data = dict(self.data, name=package)
            if package != "vendor/second":
                Path("config/conflict.yaml").write_text(package)
                raise self.module.RecipeConflict(data, "conflict")
            Path("config/clean.yaml").write_text("clean\n")
            return data, {"config/clean.yaml"}

        def install(package, phar):
            self.assertEqual(package, "vendor/missing")
            self.assertTrue(Path("vendor").is_symlink())
            self.assertEqual(self.module.changes(), set())
            Path("config/missing.yaml").write_text("installed\n")
            return dict(self.data, name=package, old_ref=None), {"config/missing.yaml"}

        with (
            mock.patch.dict(os.environ, environment),
            mock.patch.object(self.module, "discover", return_value=packages),
            mock.patch.object(self.module, "update_one", side_effect=update),
            mock.patch.object(self.module, "install_one", side_effect=install),
            mock.patch.object(self.module.shutil, "which", return_value="/usr/bin/composer"),
            mock.patch("builtins.print"),
        ):
            self.module.prepare()

        self.assertEqual(Path("config/clean.yaml").read_text(), "clean\n")
        self.assertEqual(Path("config/missing.yaml").read_text(), "installed\n")
        self.assertFalse(Path("config/conflict.yaml").exists())
        self.assertEqual(git("status", "--porcelain"), "")
        self.assertEqual(git("log", "-1", "--format=%s").strip(), "Chore(deps): Install vendor/missing recipe")
        self.assertIn("`not installed`", Path("build/recipe-updates/pr.md").read_text())
        self.assertEqual(
            [item["name"] for item in json.loads(Path("build/recipe-updates/conflicts.json").read_text())],
            ["vendor/first", "vendor/third"],
        )

    def test_confirmed_conflict_output_and_failure_guards(self):
        Path("symfony.lock").write_text(json.dumps({"vendor/package": {"recipe": {"ref": "a" * 40}}}))
        log = (
            "Updating recipe for vendor/package...\n\nYes! Recipe updated!\n"
            "The recipe was updated but with one or more conflicts.\n"
            "Run git status to see them.\nAfter resolving, commit your changes like normal.\n"
            "Additional diagnostic\n"
        )

        for returncode, suffix, status_code in ((0, "", 0), (0, "WARNING: skipped", 0), (1, "", 0), (0, "", 2)):
            with (
                self.subTest(returncode=returncode, suffix=suffix, status_code=status_code),
                mock.patch.object(self.module, "inspect", return_value=(self.data, {"config/example.yaml"})),
                mock.patch.object(self.module, "run", side_effect=[
                    subprocess.CompletedProcess([], returncode, log + suffix, ""),
                    subprocess.CompletedProcess([], status_code, "UU config/example.yaml\n", "status error"),
                ]),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                with self.assertRaises(RuntimeError) as error:
                    self.module.update_one("vendor/package", Path("/tmp/composer"), False)

                if returncode == 0 and not suffix and status_code == 0:
                    self.assertIsInstance(error.exception, self.module.RecipeConflict)
                    self.assertIn("unmerged  UU  config/example.yaml", str(error.exception))
                    self.assertIn("Open each unmerged file above and resolve its conflicts", str(error.exception))
                    self.assertIn("git add -A -- <path>", str(error.exception))
                    self.assertNotIn("Yes! Recipe updated!", stdout.getvalue())
                    self.assertIn("Additional diagnostic", stdout.getvalue())
                elif status_code:
                    self.assertIn("unable to inspect Git status", str(error.exception))
                    self.assertIn("status error", str(error.exception))
                else:
                    self.assertNotIsInstance(error.exception, self.module.RecipeConflict)

    def test_conflict_guidance_through_output_wrapper(self):
        program = """
import importlib.util
from pathlib import Path
import subprocess
import sys
from unittest import mock
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recipe_updates", sys.argv[1])
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
data = {"name": "vendor/package", "old_ref": "a" * 40, "new_ref": "b" * 40}
log = "The recipe was updated but with one or more conflicts."
results = [
    subprocess.CompletedProcess([], 0, log, ""),
    subprocess.CompletedProcess([], 0, "UU config/example.yaml\\\\nM  symfony.lock\\\\n".replace("\\\\n", "\\n"), ""),
]
with (
    mock.patch.object(module, "inspect", return_value=(data, set())),
    mock.patch.object(module, "run", side_effect=results),
    mock.patch.object(module.Path, "read_text", return_value='{"vendor/package":{"recipe":{"ref":"' + "a" * 40 + '"}}}'),
):
    try:
        module.update_one("vendor/package", Path("/tmp/composer"), False)
    except module.RecipeConflict as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        sys.exit(1)
"""
        environment = dict(
            os.environ, COLOR="never", NO_COLOR="", PROGRESS="never",
            OUTPUT_COMPACT_TOP_LEVEL="1", OUTPUT_RUN_GROUPED="0", OUTPUT_RUN_TARGET="",
        )
        result = subprocess.run(
            [
                "bash", str(ROOT / "scripts/output/command-output.sh"), "--run", "Update one Symfony recipe",
                sys.executable, str(ROOT / "scripts/output/native-output.py"), "--indent",
                "--compact-status-spacing", sys.executable, "-c", program, str(ROOT / "scripts/ci/recipe-updates.py"),
            ],
            env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, (
            "[RUN] Update one Symfony recipe\n"
            "  Updating recipe: vendor/package\n"
            "  [FAIL] vendor/package has conflicts; changes remain in the checkout.\n"
            "\n"
            "  Changed files:\n"
            "    unmerged  UU      config/example.yaml\n"
            "    modified  staged  symfony.lock\n"
            "\n"
            "  Next steps:\n"
            "    [1] Open each unmerged file above and resolve its conflicts, preserving customizations.\n"
            "        For text conflicts, remove <<<<<<<, ======= and >>>>>>> markers.\n"
            "\n"
            "    [2] Stage each reviewed resolution (replace <path> with the file path):\n"
            "        git add -A -- <path>\n"
            "\n"
            "    [3] Review all changes and check that git status reports no unmerged paths.\n"
            "\n"
            "  Review commands:\n"
            "    git status\n"
            "    git diff\n"
            "    git diff --cached\n"
            "[FAIL] Update one Symfony recipe (exit 1)\n"
        ))
        for color, no_color, highlight in (("always", "", True), ("always", "1", False)):
            with self.subTest(color=color, no_color=no_color):
                result = subprocess.run(
                    result.args,
                    env=dict(environment, COLOR=color, NO_COLOR=no_color),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual("\033[31mconfig/example.yaml\033[0m" in result.stdout, highlight)
                self.assertNotIn("\033[31msymfony.lock", result.stdout)
                for label in ("Next steps:", "[1]", "[2]", "[3]"):
                    self.assertEqual(f"\033[34m{label}\033[0m" in result.stdout, highlight)

    def test_conflict_guidance_handles_missing_unmerged_paths_and_color(self):
        Path("symfony.lock").write_text(json.dumps({"vendor/package": {"recipe": {"ref": "a" * 40}}}))

        for color, no_color, highlight in (("always", "", True), ("never", "", False), ("always", "1", False)):
            with (
                self.subTest(color=color, no_color=no_color),
                mock.patch.dict(os.environ, {"COLOR": color, "NO_COLOR": no_color}),
                mock.patch.object(self.module, "inspect", return_value=(self.data, set())),
                mock.patch.object(self.module, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, "The recipe was updated but with one or more conflicts.", ""),
                    subprocess.CompletedProcess([], 0, "M  symfony.lock\n", ""),
                ]),
                mock.patch("sys.stdout", new_callable=io.StringIO),
            ):
                with self.assertRaises(self.module.RecipeConflict) as error:
                    self.module.update_one("vendor/package", Path("/tmp/composer"), False)
                prefix, reset = ("\033[34m", "\033[0m") if highlight else ("", "")
                self.assertIn(f"{prefix}Changed files:{reset}", str(error.exception))
                self.assertIn("No unmerged files reported; inspect the changes and Flex diagnostics.", str(error.exception))

    def test_conflict_paths_are_highlighted_only_when_color_enabled(self):
        entries = [("config/example.yaml", "unmerged", "UU"), ("symfony.lock", "modified", "staged")]
        for color, no_color, red in (("always", "", True), ("never", "", False), ("always", "1", False)):
            with self.subTest(color=color, no_color=no_color), mock.patch.dict(
                os.environ, {"COLOR": color, "NO_COLOR": no_color},
            ):
                output = self.module.format_file_rows(entries, io.StringIO(), highlight_unmerged=True)
                self.assertIn(
                    f"{chr(27) + '[31m' if red else ''}config/example.yaml{chr(27) + '[0m' if red else ''}",
                    output,
                )
                self.assertNotIn("\033[31msymfony.lock", output)

    def test_ci_conflict_records_only_verified_unmerged_paths(self):
        Path("symfony.lock").write_text(json.dumps({"vendor/package": {"recipe": {"ref": "a" * 40}}}))
        log = "The recipe was updated but with one or more conflicts."
        for output, expected in (("config/example.yaml\0", ["config/example.yaml"]), ("", []),
                                 ("config/unknown.yaml\0", None)):
            with (
                self.subTest(output=output),
                mock.patch.object(self.module, "inspect", return_value=(self.data, {"config/example.yaml"})),
                mock.patch.object(self.module, "run", return_value=subprocess.CompletedProcess([], 0, log, "")),
                mock.patch.object(self.module, "checked", return_value=output),
                mock.patch("sys.stdout", new_callable=io.StringIO),
                self.assertRaises(RuntimeError) as error,
            ):
                self.module.update_one("vendor/package", Path("/tmp/composer"), True)
            if expected is None:
                self.assertNotIsInstance(error.exception, self.module.RecipeConflict)
                self.assertIn("Unexpected conflicted paths", str(error.exception))
            else:
                self.assertIsInstance(error.exception, self.module.RecipeConflict)
                self.assertEqual(vars(error.exception)["files"], expected)

    def test_issue_phase_creates_refreshes_and_rejects_bad_inputs(self):
        report = Path("build/recipe-updates")
        report.mkdir(parents=True)
        Path("bin").mkdir()
        gh = Path("bin/gh")
        gh.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as out:
    out.write(json.dumps(args) + "\\n")
if "--paginate" in args:
    print(os.environ["PAGES"])
elif os.environ.get("FAIL_API"):
    sys.exit(1)
else:
    pathlib.Path(os.environ["PAYLOAD"]).write_text(pathlib.Path(args[args.index("--input") + 1]).read_text())
    print("{}")
""")
        gh.chmod(0o755)
        git = Path("bin/git")
        git.write_text("""#!/usr/bin/env python3
import os, sys
if sys.argv[1:] == ["show", "source:symfony.lock"]:
    print(os.environ["SYMFONY_LOCK"])
elif sys.argv[1:] == ["show", "source:composer.lock"]:
    print(os.environ["COMPOSER_LOCK"])
else:
    sys.exit(1)
""")
        git.chmod(0o755)
        calls = Path("calls").resolve()
        payload = Path("payload").resolve()
        package = {"name": "vendor/package", "old_ref": "a" * 40, "new_ref": "b" * 40,
                   "files": ["config/a<&.yaml"]}
        marker = hashlib.sha256(b"master\0vendor/package").hexdigest()
        issue = {"number": 17, "body": f"<!-- symfony-recipe-conflict:{marker} -->"}
        environment = dict(
            os.environ, PATH=f"{Path('bin').resolve()}:{os.environ['PATH']}",
            GH_REPO="owner/repo", BASE_BRANCH="master", DEFAULT_BRANCH="master", UPDATE_RUN_URL="https://example.test/run",
            CALLS=str(calls), PAYLOAD=str(payload), GH_TOKEN="test-token", SOURCE_SHA="source",
            SYMFONY_LOCK="{}", COMPOSER_LOCK='{"packages": [], "packages-dev": []}',
        )

        for data, pages, fail_api, expected, method in (
            ([], [], False, 0, None),
            ([package], [[], []], False, 0, "POST"),
            ([dict(package, files=[])], [[]], False, 0, "POST"),
            ([dict(package, old_ref=None)], [[]], False, 0, "POST"),
            ([package], [[], [issue]], False, 0, "PATCH"),
            ([package], [[issue, issue]], False, 1, None),
            ([package, package], [], False, 1, None),
            ([dict(package, name="bad name")], [], False, 1, None),
            ([dict(package, files=["config/a\ninjected"])], [], False, 1, None),
            ([dict(package, files="bad")], [], False, 1, None),
            ([package], {}, False, 1, None),
            ([package], [[]], True, 1, "POST"),
        ):
            with self.subTest(data=data, pages=pages, fail_api=fail_api):
                (report / "conflicts.json").write_text(json.dumps(data))
                (report / "outdated.json").write_text(json.dumps([package["name"]]))
                calls.unlink(missing_ok=True)
                result = subprocess.run(
                    ["bash", str(ROOT / "scripts/ci/recipe-updates.sh"), "issues"],
                    env=dict(environment, PAGES=json.dumps(pages), FAIL_API="1" if fail_api else ""),
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, expected, result.stderr)
                invocations = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
                writes = [args for args in invocations if "--method" in args]
                self.assertEqual([args[args.index("--method") + 1] for args in writes], [method] if method else [])
                if method == "PATCH":
                    self.assertIn("repos/owner/repo/issues/17", writes[0])
                if method and not fail_api:
                    body = json.loads(payload.read_text())["body"]
                    self.assertIn("**Files requiring manual resolution:**", body)
                    if data[0]["files"]:
                        self.assertIn("- [ ] Resolve <code>config/a&lt;&amp;.yaml</code>", body)
                    else:
                        self.assertIn("No unmerged paths reported", body)
                    self.assertIn("**Resolution steps:**", body)
                    self.assertIn("ensure tracked changes are clean", body)
                    self.assertIn("including any deletion", body)
                    self.assertIn("check that no unmerged paths remain", body)
                    if data[0]["old_ref"] is None:
                        self.assertIn("<!-- symfony-recipe-installation -->", body)
                        self.assertIn("composer recipes:install vendor/package --force -v", body)
                        self.assertNotIn("make recipe-update", body)

    def test_closure_phase_checks_current_and_removed_recipes_before_updates(self):
        Path("scripts/ci").mkdir(parents=True)
        Path("scripts/ci/recipe-updates.sh").symlink_to(ROOT / "scripts/ci/recipe-updates.sh")
        workflow = yaml.safe_load((ROOT / ".github/workflows/symfony-recipe-updates.yml").read_text())
        closure = next(
            step for step in workflow["jobs"]["update"]["steps"] if step["name"] == "Close obsolete recipe conflict issues"
        )
        Path("bin").mkdir()
        git = Path("bin/git")
        git.write_text("""#!/usr/bin/env python3
import os, sys
if sys.argv[1:] == ["show", "source:symfony.lock"]:
    print(os.environ["SYMFONY_LOCK"])
elif sys.argv[1:] == ["show", "source:composer.lock"]:
    print(os.environ["COMPOSER_LOCK"])
elif sys.argv[1:] == ["rev-parse", "HEAD"]:
    print("source")
elif sys.argv[1:] == ["status", "--porcelain", "--untracked-files=all"]:
    if os.environ.get("FAIL_GIT"):
        sys.exit(7)
    print(os.environ.get("DIRTY", ""), end="")
elif sys.argv[1:] == ["ls-remote", "--exit-code", "origin", "refs/heads/master"]:
    print(os.environ.get("REMOTE_SHA", "source"))
else:
    sys.exit(1)
""")
        git.chmod(0o755)
        gh = Path("bin/gh")
        gh.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
if "--paginate" in args:
    print(os.environ["PAGES"])
else:
    with open(os.environ["CALLS"], "a") as out:
        out.write(json.dumps([args, json.loads(pathlib.Path(args[-1]).read_text())]) + "\\n")
    if os.environ.get("FAIL_API"):
        sys.exit(1)
    print("{}")
""")
        gh.chmod(0o755)
        docker = Path("bin/docker")
        docker.write_text("""#!/usr/bin/env python3
import os, sys
args = sys.argv[-3:]
if args[0] != "--current-state" or args[2] != "a" * 40:
    sys.exit(1)
sys.stdin.read()
if os.environ.get("FAIL_VERIFY") and args[1] == "vendor/current":
    sys.exit(1)
print(os.environ.get("STATE", "outdated" if args[1] == "vendor/outdated" else "current"))
""")
        docker.chmod(0o755)
        calls = Path("calls").resolve()

        def issue(number, branch, package, pull_request=False):
            marker = hashlib.sha256(f"{branch}\0{package}".encode()).hexdigest()
            result = {"number": number, "title": f"Resolve Symfony recipe conflict: {package}",
                      "body": f"<!-- symfony-recipe-conflict:{marker} -->"}
            if pull_request:
                result["pull_request"] = {}
            return result

        packages = ["vendor/current", "vendor/outdated", "vendor/removed", "vendor/other", "vendor/no-recipe"]
        lock = {name: {"recipe": {"ref": "a" * 40}} for name in packages}
        lock.pop("vendor/no-recipe")
        composer = {"packages": [{"name": name} for name in packages if name != "vendor/removed"],
                    "packages-dev": []}
        pages = [[issue(1, "master", "vendor/current"), issue(2, "master", "vendor/outdated")],
                 [issue(3, "master", "vendor/removed"), issue(4, "other", "vendor/other"),
                  issue(5, "master", "vendor/current", pull_request=True),
                  issue(6, "master", "vendor/no-recipe"),
                  {"number": 7, "title": "Resolve Symfony recipe conflict: vendor/manual", "body": "Manual issue"}]]
        environment = dict(
            os.environ, PATH=f"{Path('bin').resolve()}:{os.environ['PATH']}",
            GH_REPO="owner/repo", BASE_BRANCH="master", DEFAULT_BRANCH="master", UPDATE_RUN_URL="https://example.test/run",
            GH_TOKEN="test-token", SOURCE_SHA="source", CALLS=str(calls),
            SYMFONY_LOCK=json.dumps(lock), COMPOSER_LOCK=json.dumps(composer), PAGES=json.dumps(pages),
        )
        def run(**overrides):
            return subprocess.run(
                ["bash", "-euo", "pipefail", "-c", closure["run"]],
                env=dict(environment, **overrides), capture_output=True, text=True, check=False,
            )

        result = run()
        self.assertEqual(result.returncode, 0, result.stderr)
        writes = [json.loads(line) for line in calls.read_text().splitlines()]
        self.assertEqual(len(writes), 3)
        self.assertIn("repos/owner/repo/issues/1", writes[0][0])
        self.assertEqual(writes[0][1], {"state": "closed", "state_reason": "completed"})
        self.assertEqual(
            {args[args.index("--method") + 2]: payload["state_reason"] for args, payload in writes},
            {"repos/owner/repo/issues/1": "completed", "repos/owner/repo/issues/3": "not_planned",
             "repos/owner/repo/issues/6": "not_planned"},
        )
        self.assertIn("Closed obsolete conflict issue #1", result.stdout)

        calls.unlink()
        result = run(PAGES=json.dumps([[issue(1, "master", "vendor/current")] * 2]))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(calls.exists())

        result = run(FAIL_API="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(calls.exists())

        calls.unlink()
        result = run(FAIL_VERIFY="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("keeping issue #1 open", result.stderr)
        writes = [json.loads(line) for line in calls.read_text().splitlines()]
        self.assertEqual(len(writes), 2)
        self.assertTrue(all("repos/owner/repo/issues/1" not in args for args, _ in writes))

        calls.unlink()
        result = run(COMPOSER_LOCK="{}")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(calls.exists())

        for overrides in (
            {"SYMFONY_LOCK": '{"vendor/current": {"recipe": null}}'},
            {"SYMFONY_LOCK": '{"vendor/current": {"recipe": {"ref": "invalid"}}}'},
            {"REMOTE_SHA": "moved"},
            {"DIRTY": " M symfony.lock"},
            {"FAIL_GIT": "1"},
            {"PAGES": "{}"},
        ):
            with self.subTest(overrides=overrides):
                result = run(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(calls.exists())

        result = run(PAGES=json.dumps([[issue(1, "master", "vendor/current")]]), STATE="unknown")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(calls.exists())

        result = run(PAGES=json.dumps([[issue(1, "master", "vendor/current")]]), STATE="outdated")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(calls.exists())

        result = run(PAGES="[]")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(calls.exists())

        result = run(
            PAGES=json.dumps([[issue(6, "master", "vendor/no-recipe")]]),
            SYMFONY_LOCK='{"vendor/no-recipe": {"version": "1.0"}}',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(calls.read_text())[1]["state_reason"], "not_planned")
        calls.unlink()
        installation = issue(6, "master", "vendor/no-recipe")
        installation["body"] += "\n<!-- symfony-recipe-installation -->"
        result = run(PAGES=json.dumps([[installation]]))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(calls.exists())

        result = run(PAGES=json.dumps([[installation]]),
                     COMPOSER_LOCK='{"packages": [], "packages-dev": []}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(calls.read_text())[1]["state_reason"], "not_planned")
        calls.unlink()
        result = run(PAGES=json.dumps([[installation]]),
                     SYMFONY_LOCK=json.dumps({"vendor/no-recipe": {"recipe": {"ref": "a" * 40}}}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(calls.read_text())[1]["state_reason"], "completed")

    def test_recipe_overview_reports_conflicts_publication_and_missing_results(self):
        Path("scripts/ci").mkdir(parents=True)
        (Path("scripts/ci") / "ci-workflow-overview.sh").symlink_to(ROOT / "scripts/ci/ci-workflow-overview.sh")
        report = Path("build/recipe-updates")
        report.mkdir(parents=True)
        summary = Path("summary").resolve()
        conflict = [{"name": "vendor/package", "files": ["config/a<&.yaml"]}]

        for data, recipes, issues, verify, updates, pr, url, expected in (
            (conflict, "success", "success", "success", "true", "success",
             "https://github.com/owner/repo/pull/42", "Review the per-recipe conflict issues"),
            (conflict, "success", "failure", "success", "true", "skipped", "",
             "Issue publication did not complete"),
            ([], "success", "success", "success", "false", "skipped", "", "no update PR was requested"),
            (None, "failure", "skipped", "skipped", "", "skipped", "", "Conflict results are unavailable"),
            ([{"name": "vendor/package", "files": "bad"}], "success", "skipped", "skipped", "", "skipped", "",
             "Conflict results are unavailable"),
        ):
            with self.subTest(data=data, issues=issues, pr=pr):
                summary.unlink(missing_ok=True)
                (report / "conflicts.json").write_text(json.dumps(data))
                closure_state = "success" if recipes == "failure" else issues
                result = subprocess.run(
                    ["bash", str(ROOT / "scripts/ci/recipe-update-overview.sh")],
                    env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary), EVENT_NAME="schedule",
                             PRIOR_STATUS="success" if issues == "success" else "failure", BOOTSTRAP="success",
                             RECIPES=recipes, VERIFY=verify, ISSUES=issues, HAS_UPDATES=updates,
                             CLOSURE=closure_state,
                             PR_OUTCOME=pr, PR_URL=url), capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                body = summary.read_text()
                self.assertIn(expected, body)
                self.assertIn(f"| Obsolete recipe issue closure | {closure_state} |", body)
                if data == conflict:
                    self.assertIn("<code>config/a&lt;&amp;.yaml</code>", body)
                if url:
                    self.assertIn(url, body)

    def test_recipe_issue_modes_do_not_operate_on_nondefault_branches(self):
        for mode in ("issues", "close-issues"):
            for default_branch in ("master", "main"):
                with self.subTest(mode=mode, default_branch=default_branch):
                    environment = dict(os.environ, BASE_BRANCH="feature/recipe-fix", DEFAULT_BRANCH=default_branch)
                    result = subprocess.run(
                        ["bash", str(ROOT / "scripts/ci/recipe-updates.sh"), mode],
                        env=environment, capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("restricted to the repository default branch", result.stdout)

            environment = dict(os.environ, BASE_BRANCH="master")
            environment.pop("DEFAULT_BRANCH", None)
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/ci/recipe-updates.sh"), mode],
                env=environment, capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("DEFAULT_BRANCH is required", result.stderr)

    def test_workflow_uses_scoped_credentials_and_verifies_before_publication(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/symfony-recipe-updates.yml").read_text())
        self.assertEqual(workflow[True]["schedule"], [{"cron": "13 6 * * *"}])
        steps = workflow["jobs"]["update"]["steps"]
        names = [step["name"] for step in steps]
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(workflow["jobs"]["update"]["permissions"], {"contents": "read", "issues": "write"})
        self.assertLess(names.index("Close obsolete recipe conflict issues"), names.index("Inspect and update installed recipes"))
        closure = next(step for step in steps if step["name"] == "Close obsolete recipe conflict issues")
        self.assertEqual(closure["run"], "bash scripts/ci/recipe-updates.sh close-issues")
        self.assertEqual(closure["env"]["SOURCE_SHA"], "${{ github.sha }}")
        self.assertNotIn("continue-on-error", closure)
        for name in ("Close obsolete recipe conflict issues", "Reconcile recipe conflict issues"):
            step = next(step for step in steps if step["name"] == name)
            self.assertEqual(step["if"], "${{ github.ref_name == github.event.repository.default_branch }}")
            self.assertEqual(step["env"]["DEFAULT_BRANCH"], "${{ github.event.repository.default_branch }}")
        self.assertLess(names.index("Verify recipe diff and unchanged base"), names.index("Reconcile recipe conflict issues"))
        self.assertLess(names.index("Reconcile recipe conflict issues"), names.index("Create or update recipe pull request"))
        self.assertLess(names.index("Verify recipe diff and unchanged base"), names.index("Create or update recipe pull request"))
        checkout = next(step for step in steps if step["name"] == "Check out the selected branch")
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertNotIn("pull_request_target", (ROOT / ".github/workflows/symfony-recipe-updates.yml").read_text())
        publish = next(step for step in steps if step["name"] == "Create or update recipe pull request")
        self.assertIn("steps.details.outputs.has_updates == 'true'", publish["if"])

    def test_publication_guard_rejects_bad_paths_failures_and_changed_base(self):
        Path("build/recipe-updates").mkdir(parents=True)
        Path("bin").mkdir()
        git = Path("bin/git")
        git.write_text("""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
mode = os.environ["MODE"]
if args[0] == "status":
    if mode == "status-failure":
        sys.exit(7)
    if mode == "dirty":
        print("?? unexpected")
elif args[:2] == ["diff", "--name-only"]:
    if mode == "forbidden":
        sys.stdout.write(".github/workflows/evil.yml\\\\0".replace("\\\\0", "\\0"))
    elif mode != "empty":
        sys.stdout.write("config/example.yaml\\\\0".replace("\\\\0", "\\0"))
elif args[0] == "ls-remote":
    print(("different" if mode == "moved" else "source") + "\\trefs/heads/master")
elif args[:2] != ["diff", "--check"]:
    sys.exit(99)
""")
        git.chmod(0o755)
        output = Path("output")
        environment = dict(
            os.environ, PATH=f"{Path('bin').resolve()}:{os.environ['PATH']}",
            BASE_BRANCH="master", SOURCE_SHA="source", GITHUB_OUTPUT=str(output),
        )

        for mode, expected in (("normal", 0), ("empty", 0), ("forbidden", 1),
                               ("dirty", 1), ("moved", 1), ("status-failure", 7)):
            output.unlink(missing_ok=True)
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/ci/recipe-updates.sh"), "verify"],
                env=dict(environment, MODE=mode), capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, expected, result.stderr)

            if expected == 0:
                self.assertIn(f"has_updates={'false' if mode == 'empty' else 'true'}", output.read_text())
            else:
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
