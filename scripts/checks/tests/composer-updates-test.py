#!/usr/bin/env python3
"""Test Composer automation, major-issue reconciliation and workflow boundaries."""

# Usage (repository root inside the PHP development container):
#   python3 scripts/checks/tests/composer-updates-test.py
# Aggregate caller: scripts/checks/lint-workflows.sh (make lint-workflows).
# Commands use temporary fixtures and mocked Composer/GitHub by default.
# A local Composer repository test exercises the real solver without network.

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "scripts/checks/update-composer-packages.py"
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/composer-updates.yml").read_text())


class ComposerUpdatesTest(unittest.TestCase):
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
with Path("calls").open("a") as out:
    out.write(json.dumps(args) + "\\n")
project = Path(args[0].split("=", 1)[1])
manifest = project / "composer.json"
lock = project / "composer.lock"
data = json.loads(lock.read_text())
if os.environ["MODE"] == "command-failure":
    print("fixture network error", file=sys.stderr)
    sys.exit(7)
if "require" in args:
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

    def write_discovery(self, mode=""):
        for level, latest in (("latest", "2.0.0"), ("minor", "1.4.0"), ("patch", "1.2.4")):
            projects = []

            for name in (".", "tools/analyzer"):
                manifest = json.loads((self.root / name / "composer.json").read_text())
                requirements = manifest.get("require", {}) | manifest.get("require-dev", {})
                package = "symfony/package" if "symfony/package" in requirements else "vendor/package"
                projects.append({"path": name, "packages": [] if mode == "clean" else [
                    {"name": package, "version": "1.2.3", "latest": latest},
                ]})

            (self.reports / f"{level}.json").write_text(json.dumps({"projects": projects}))

    def discover(self, **environment):
        self.write_discovery(environment.get("MODE", ""))
        result = self.run_helper("discover", **environment)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exact_pins_minor_updates_major_inventory_and_tool_order(self):
        self.discover()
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
        self.assertIn("await normal PR CI", body)
        self.assertIn("passed inside the development", body)

        for line in (ROOT / ".github/pull_request_template.md").read_text().splitlines():
            if line.startswith("#") or line.startswith("* ["):
                self.assertIn(line, body)

        calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
        updates = [args for args in calls if "update" in args]

        self.assertTrue(all("--ignore-platform-reqs" not in args for args in updates))
        self.assertTrue(all("--no-plugins" in args and "--no-scripts" in args for args in calls))
        self.assertTrue(all("vendor/transitive:>=2.1.0 <3.0.0" in args for args in updates))
        manifest = json.loads((self.root / "composer.json").read_text())
        self.assertEqual(manifest["require"]["php"], "^8.5.13")
        self.assertEqual(manifest["require"]["ext-json"], "*")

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

    def test_missing_partial_duplicate_and_invalid_discovery_never_mean_no_updates(self):
        for payload in ({}, {"projects": []}, {"projects": [{"path": ".", "packages": []}]},
                        {"projects": [{"path": ".", "packages": []}, {"path": ".", "packages": []}]}):
            with self.subTest(payload=payload):
                (self.reports / "latest.json").write_text(json.dumps(payload))
                result = self.run_helper("discover")
                self.assertNotEqual(result.returncode, 0)

        (self.reports / "latest.json").unlink()
        self.assertNotEqual(self.run_helper("discover").returncode, 0)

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
                self.assertIn("`vendor/package` in `.`", body)
                self.assertIn("`vendor/package` in `tools/analyzer`", body)
                self.assertIn("not installed automatically", body)
                self.assertIn("Latest discovery:", body)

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
        git = self.bin / "git"
        git.write_text("""#!/usr/bin/env python3
import os, sys
if sys.argv[1] == "diff":
    for path in os.environ["CHANGED_PATHS"].splitlines():
        sys.stdout.write(path + "\\0")
elif sys.argv[1] == "ls-remote":
    print(os.environ["REMOTE_SHA"] + "\\trefs/heads/master")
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
            ("composer.lock", "new-base", 1),
            ("", "abc", 0),
        ):
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", guard], cwd=self.root,
                env=environment | {"CHANGED_PATHS": changed, "REMOTE_SHA": remote},
                text=True, capture_output=True, check=False, timeout=10,
            )
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)

    def test_workflow_schedule_permissions_scope_and_phase_order(self):
        self.assertEqual(set(WORKFLOW[True]), {"schedule", "workflow_dispatch"})
        self.assertEqual(WORKFLOW[True]["schedule"], [{"cron": "43 5 * * 1"}])
        job = WORKFLOW["jobs"]["update"]
        self.assertEqual(job["permissions"], {"contents": "read", "issues": "write"})
        steps = job["steps"]
        names = [item["name"] for item in steps]
        discovery = next(item["run"] for item in steps if item["name"] == "Discover updates through existing Make checks")

        for level in ("latest", "minor", "patch"):
            self.assertIn(f"make check-dependencies-{level}", discovery)
            self.assertIn(f"> build/composer-updates/{level}.json", discovery)

        self.assertEqual(discovery.count("--ignore-platform-reqs"), 1)
        self.assertEqual(discovery.count("--locked"), 3)
        self.assertLess(names.index("Commit tool updates separately"),
                        names.index("Update and validate application packages"))
        pr = next(item for item in steps if item.get("id") == "pull-request")

        self.assertNotIn("github.token", pr["with"]["token"])
        self.assertEqual(set(pr["with"]["add-paths"].split()), {
            "composer.json", "composer.lock", "tools/*/composer.json", "tools/*/composer.lock",
        })
        self.assertIn("steps.details.outputs.branch", pr["with"]["branch"])
        self.assertIn("git diff --cached --quiet", next(item["run"] for item in steps
                                                     if item["name"] == "Commit tool updates separately"))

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
