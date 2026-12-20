#!/usr/bin/env python3
"""Test Composer automation, major-issue reconciliation and workflow boundaries."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#     make test-composer-updates
#   To run only Composer tests from the repository root inside the container:
#     python3 scripts/checks/tests/composer-updates-test.py ComposerUpdatesTest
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

recipe_spec = importlib.util.spec_from_file_location(
    "recipe_updates_test", Path(__file__).with_name("recipe-updates-test.py"),
)
if recipe_spec is None or recipe_spec.loader is None:
    raise ImportError("Cannot load recipe update regression tests.")

recipe_tests = importlib.util.module_from_spec(recipe_spec)
sys.modules[recipe_spec.name] = recipe_tests
with mock.patch.object(sys, "dont_write_bytecode", True):
    recipe_spec.loader.exec_module(recipe_tests)

RecipeUpdatesTest = recipe_tests.RecipeUpdatesTest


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


if __name__ == "__main__":
    unittest.main()
