#!/usr/bin/env python3
"""Test trusted automatic PR rebase workflow contracts offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#   To run only this suite from the repository root inside the container:
#     python3 scripts/ci/tests/auto-rebase-test.py
#
# Details:
#   Uses isolated temporary Git repositories and mocked GitHub responses. No
#   production branch, network request, or workflow is modified or dispatched.
#
# Callers:
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.
#
from pathlib import Path
from copy import deepcopy
import importlib.util
from io import BytesIO, StringIO
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import yaml


ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github/workflows/auto-rebase.yml"
SCRIPT = ROOT / "scripts/ci/auto-rebase.py"


def load_script():
    spec = importlib.util.spec_from_file_location("auto_rebase", SCRIPT)

    if spec is None or spec.loader is None:
        raise ImportError("Cannot load auto-rebase helper")

    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


class AutoRebaseWorkflowTest(unittest.TestCase):
    def test_reconciliation_runs_from_trusted_default_branch(self):
        self.assertTrue(WORKFLOW.is_file(), "The automatic rebase workflow must exist")
        workflow = yaml.safe_load(WORKFLOW.read_text())
        events = workflow[True]

        self.assertEqual(events["repository_dispatch"]["types"], ["auto-rebase-pull-requests"])
        self.assertIn("workflow_dispatch", events)
        self.assertIn("schedule", events)
        self.assertEqual(events["workflow_run"]["workflows"], ["CI"])
        self.assertEqual(events["workflow_run"]["types"], ["completed"])
        self.assertEqual(events["push"], {"branches": ["master"]})
        self.assertNotIn("pull_request_target", events)

        steps = workflow["jobs"]["rebase"]["steps"]
        checkout = next(step for step in steps if "actions/checkout@" in step.get("uses", ""))
        reject = next(step for step in steps if step.get("name") == "Reject manual runs outside the default branch")

        self.assertEqual(checkout["with"]["ref"], "${{ github.event.repository.default_branch }}")
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertEqual(
            reject["if"],
            "${{ github.event_name == 'workflow_dispatch' && "
            "github.ref != format('refs/heads/{0}', github.event.repository.default_branch) }}",
        )
        self.assertEqual(reject["run"], "exit 1")
        self.assertLess(steps.index(reject), steps.index(checkout))
        authentication = next(step for step in steps if step.get("id") == "authentication")
        self.assertLess(steps.index(reject), steps.index(authentication))

    def test_snapshot_boundary_requires_proven_unchanged_history(self):
        helper = load_script()
        ancestors = {
            ("old-base", "old-head"),
            ("old-base", "new-head"),
            ("old-head", "new-head"),
            ("old-base", "new-base"),
        }
        def is_ancestor(parent, child):
            return parent == child or (parent, child) in ancestors

        snapshot = {
            "base_ref": "master",
            "base_sha": "old-base",
            "head_ref": "feature",
            "head_sha": "old-head",
        }
        pr = {"base_ref": "master", "head_ref": "feature"}

        self.assertEqual(
            helper.saved_boundary(pr, snapshot, "new-head", is_ancestor),
            "old-base",
        )
        self.assertIsNone(helper.saved_boundary(pr, snapshot, "rewritten-head", is_ancestor))
        self.assertIsNone(helper.saved_boundary(dict(pr, base_ref="other"), snapshot, "new-head", is_ancestor))
        self.assertEqual(
            helper.saved_boundary(dict(pr, base_ref="other"), snapshot, "new-head", is_ancestor, "new-base"),
            "old-base",
        )
        self.assertIsNone(
            helper.saved_boundary(dict(pr, base_ref="other"), snapshot, "new-head", is_ancestor, "unrelated"),
        )
        self.assertIsNone(helper.saved_boundary(pr, dict(snapshot, base_sha="unrelated"), "new-head", is_ancestor))

    def test_stacks_are_ordered_parent_first_and_cycles_fail_closed(self):
        helper = load_script()
        prs = [
            {"number": 3, "head_ref": "child", "base_ref": "parent"},
            {"number": 1, "head_ref": "parent", "base_ref": "master"},
            {"number": 2, "head_ref": "other", "base_ref": "master"},
        ]

        ordered, blocked = helper.order_prs(prs)

        self.assertEqual(blocked, set())
        self.assertLess(ordered.index(prs[1]), ordered.index(prs[0]))

        cyclic = [
            {"number": 4, "head_ref": "a", "base_ref": "b"},
            {"number": 5, "head_ref": "b", "base_ref": "a"},
            {"number": 6, "head_ref": "c", "base_ref": "a"},
        ]
        ordered, blocked = helper.order_prs(cyclic)

        self.assertEqual(ordered, [])
        self.assertEqual(blocked, {4, 5, 6})

    def test_only_default_branch_runs_supply_snapshots(self):
        helper = load_script()
        archived = BytesIO()
        expected = {
            "1": {"base_ref": "master", "base_sha": "a" * 40,
                  "head_ref": "feature", "head_sha": "b" * 40},
        }

        with zipfile.ZipFile(archived, "w") as archive:
            archive.writestr("state.json", json.dumps({"version": 1, "prs": expected}))

        artifacts = [{"artifacts": [{"id": 42, "name": "auto-rebase-state-7-2", "expired": False,
                                      "size_in_bytes": 1000}]}]

        for event in ("workflow_run", "push"):
            runs = [{"workflow_runs": [
                {"id": 10, "run_attempt": 1, "head_branch": "master", "event": event,
                 "head_repository": {"full_name": "owner/repo"}, "updated_at": "4"},
                {"id": 9, "run_attempt": 1, "head_branch": "master", "event": event,
                 "head_repository": {"full_name": "other/repo"}, "updated_at": "3"},
                {"id": 8, "run_attempt": 1, "head_branch": "untrusted", "event": event,
                 "head_repository": {"full_name": "owner/repo"}, "updated_at": "2"},
                {"id": 7, "run_attempt": 2, "head_branch": "master", "event": event,
                 "head_sha": "d" * 40,
                 "head_repository": {"full_name": "owner/repo"}, "updated_at": "1"},
            ]}]
            responses: list[object] = [runs]

            if event == "push":
                responses.extend([
                    {"commit": {"sha": "f" * 40}},
                    {"status": "ahead", "base_commit": {"sha": "d" * 40},
                     "merge_base_commit": {"sha": "d" * 40}},
                ])

            responses.extend([artifacts, archived.getvalue()])

            with (
                self.subTest(event=event),
                patch.object(helper, "api", side_effect=responses) as api,
            ):
                self.assertEqual(helper.load_state("owner/repo", "master", 10), expected)

            calls = " ".join(str(call) for call in api.call_args_list)

            for run_id in (8, 9, 10):
                self.assertNotIn(f"/runs/{run_id}/", calls)

    def test_push_and_manual_snapshots_require_default_branch_ancestry(self):
        helper = load_script()
        archived = BytesIO()
        expected = {
            "1": {"base_ref": "master", "base_sha": "a" * 40,
                  "head_ref": "feature", "head_sha": "b" * 40},
        }

        with zipfile.ZipFile(archived, "w") as archive:
            archive.writestr("state.json", json.dumps({"version": 1, "prs": expected}))

        untrusted = "c" * 40
        trusted = "d" * 40
        runs = [{"workflow_runs": [
            {"id": 9, "run_attempt": 1, "head_branch": "untrusted", "event": "workflow_dispatch",
             "head_repository": {"full_name": "owner/repo"}, "updated_at": "3"},
            {"id": 8, "run_attempt": 1, "head_branch": "master", "head_sha": untrusted,
             "event": "workflow_dispatch", "head_repository": {"full_name": "owner/repo"}, "updated_at": "2"},
            {"id": 7, "run_attempt": 1, "head_branch": "master", "event": "workflow_dispatch",
             "head_sha": trusted, "head_repository": {"full_name": "owner/repo"}, "updated_at": "1"},
        ]}]
        comparisons = [
            {"status": "diverged", "base_commit": {"sha": untrusted}, "merge_base_commit": {"sha": "e" * 40}},
            {"status": "ahead", "base_commit": {"sha": trusted}, "merge_base_commit": {"sha": trusted}},
        ]
        artifacts = [{"artifacts": [{"id": 42, "name": "auto-rebase-state-7-1", "expired": False,
                                      "size_in_bytes": 1000}]}]

        branch = {"commit": {"sha": "f" * 40}}

        for event in ("workflow_dispatch", "push"):
            for run in runs[0]["workflow_runs"]:
                run["event"] = event

            with (
                self.subTest(event=event),
                patch.object(helper, "api", side_effect=[
                    runs, branch, *comparisons, artifacts, archived.getvalue(),
                ]) as api,
            ):
                self.assertEqual(helper.load_state("owner/repo", "master", 10), expected)

            calls = " ".join(str(call) for call in api.call_args_list)
            self.assertNotIn("/runs/9/", calls)
            self.assertNotIn("/runs/8/", calls)
            self.assertIn("/runs/7/", calls)
            self.assertIn(f"/compare/{trusted}...{'f' * 40}", calls)

    def test_push_and_manual_snapshot_ancestry_errors_are_not_ignored(self):
        helper = load_script()
        head = "d" * 40
        runs = [{"workflow_runs": [
            {"id": 7, "run_attempt": 1, "head_branch": "master", "event": "workflow_dispatch",
             "head_sha": head, "head_repository": {"full_name": "owner/repo"}, "updated_at": "1"},
        ]}]
        comparisons = (
            {},
            {"status": "ahead", "base_commit": {"sha": "a" * 40}, "merge_base_commit": {"sha": head}},
            helper.RebaseError("API unavailable"),
        )

        for event in ("workflow_dispatch", "push"):
            runs[0]["workflow_runs"][0]["event"] = event

            for comparison in comparisons:
                responses = [runs, {"commit": {"sha": "f" * 40}}, comparison]

                with self.subTest(event=event, comparison=comparison), patch.object(helper, "api", side_effect=responses):
                    with self.assertRaises(helper.RebaseError):
                        helper.load_state("owner/repo", "master", 10)

    def test_retargeted_or_closed_pr_is_not_published(self):
        helper = load_script()
        pr = {"number": 1, "base_ref": "master", "head_ref": "feature"}
        current = {
            "state": "open",
            "base": {"ref": "different", "repo": {"full_name": "owner/repo"}},
            "head": {"ref": "feature", "sha": "a" * 40, "repo": {"full_name": "owner/repo"}},
        }

        with patch.object(helper, "api", return_value=current):
            with self.assertRaisesRegex(helper.RebaseError, "changed"):
                helper.assert_live_pr("owner/repo", pr, "a" * 40)

    def test_authentication_requires_complete_app_credentials_or_a_pat(self):
        helper = ROOT / "scripts/docker/select-maintenance-pr-auth.sh"

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "output"
            summary = Path(temporary) / "summary"
            environment = dict(
                os.environ, APP_CLIENT_ID="", APP_PRIVATE_KEY="", UPDATE_TOKEN="",
                GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary),
            )

            for credentials, status, expected in (
                ({}, 1, None),
                ({"UPDATE_TOKEN": "fixture-pat"}, 0, "app=false"),
                ({"APP_CLIENT_ID": "fixture-id", "APP_PRIVATE_KEY": "fixture-key"}, 0, "app=true"),
                ({"APP_CLIENT_ID": "fixture-id", "UPDATE_TOKEN": "fixture-pat"}, 1, None),
            ):
                with self.subTest(credentials=tuple(credentials)):
                    result = subprocess.run(
                        ["bash", str(helper), "auto-rebase"], cwd=ROOT,
                        env=environment | credentials, capture_output=True, text=True, check=False,
                    )

                    self.assertEqual(result.returncode, status, result.stderr)

                    if expected:
                        self.assertIn(expected, output.read_text())

    def test_main_reports_partial_results_with_clickable_pr_references(self):
        helper = load_script()

        def partial_results(_repo, _repository, _prs, _state, _path, report):
            messages = [
                "PR #1: needs manual attention: PR history contains signed commits",
                "PR #2: needs manual attention: parent PR #1 was not updated",
                "PR #3: rebased",
            ]

            for message in messages:
                report(message)

            return messages, False

        with tempfile.TemporaryDirectory() as temporary:
            summary = Path(temporary) / "summary"
            output = StringIO()
            environment = {
                "GITHUB_REPOSITORY": "owner/repo", "REBASE_TOKEN": "fixture-token",
                "DEFAULT_BRANCH": "master", "RUNNER_TEMP": temporary,
                "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_RUN_ID": "10",
            }

            with (
                patch.dict(os.environ, environment),
                patch.object(helper, "GIT_AUTH", None),
                patch.object(helper, "load_state", return_value={}),
                patch.object(helper, "api", return_value=[[]]),
                patch.object(helper, "git"),
                patch.object(helper, "refresh_refs"),
                patch.object(helper, "reconcile", side_effect=partial_results),
                patch("sys.stdout", output),
            ):
                self.assertEqual(helper.main(), 0)

            text = summary.read_text()
            self.assertIn("[PR #1](https://github.com/owner/repo/pull/1)", text)
            self.assertIn("[PR #2](https://github.com/owner/repo/pull/2)", text)
            self.assertIn("[PR #3](https://github.com/owner/repo/pull/3)", text)
            self.assertIn("Completed with PRs needing manual attention", text)
            self.assertIn("PR #1: needs manual attention", output.getvalue())

    def test_main_keeps_operational_failures_nonzero(self):
        helper = load_script()

        def operational_failure(_repo, _repository, _prs, _state, _path, report):
            message = "PR #4: failed: push failed or the head branch changed"
            report(message)

            return [message], True

        with tempfile.TemporaryDirectory() as temporary:
            summary = Path(temporary) / "summary"
            environment = {
                "GITHUB_REPOSITORY": "owner/repo", "REBASE_TOKEN": "fixture-token",
                "DEFAULT_BRANCH": "master", "RUNNER_TEMP": temporary,
                "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_RUN_ID": "10",
            }

            with (
                patch.dict(os.environ, environment),
                patch.object(helper, "GIT_AUTH", None),
                patch.object(helper, "load_state", return_value={}),
                patch.object(helper, "api", return_value=[[]]),
                patch.object(helper, "git"),
                patch.object(helper, "refresh_refs"),
                patch.object(helper, "reconcile", side_effect=operational_failure),
                patch("sys.stdout", StringIO()),
            ):
                self.assertEqual(helper.main(), 1)

            text = summary.read_text()
            self.assertIn("[PR #4](https://github.com/owner/repo/pull/4): failed", text)
            self.assertIn("Failed: operational errors", text)
            self.assertNotIn("Completed:", text)

    def test_fatal_errors_write_a_failed_summary_and_remain_nonzero(self):
        helper = load_script()

        with tempfile.TemporaryDirectory() as temporary:
            summary = Path(temporary) / "summary"
            environment = {
                "GITHUB_REPOSITORY": "owner/repo", "REBASE_TOKEN": "fixture-token",
                "DEFAULT_BRANCH": "master", "RUNNER_TEMP": temporary,
                "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_RUN_ID": "10",
            }

            for stage, error in (
                ("load_state", helper.RebaseError("API unavailable")),
                ("load_state", TypeError("Malformed workflow run response")),
                ("reconcile", helper.RebaseAbortError("Failed rebase could not be aborted")),
            ):
                summary.write_text("")
                stderr = StringIO()

                with (
                    self.subTest(stage=stage),
                    patch.dict(os.environ, environment),
                    patch.object(helper, "GIT_AUTH", None),
                    patch.object(helper, "load_state", return_value={}),
                    patch.object(helper, "api", return_value=[[]]),
                    patch.object(helper, "git"),
                    patch.object(helper, "refresh_refs"),
                    patch.object(helper, stage, side_effect=error),
                    patch("sys.stderr", stderr),
                ):
                    self.assertEqual(helper.run(), 1)

                self.assertIn("Failed: an operational error", summary.read_text())
                self.assertIn(str(error), stderr.getvalue())


class AutoRebaseGitTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.git("init", "--quiet")
        self.git("branch", "-M", "master")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.commit("base.txt", "base", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            env={"PATH": os.environ["PATH"], "HOME": str(self.root),
                 "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
            capture_output=True, text=True, check=True,
        )

        return result.stdout.strip()

    def commit(self, path, text, message):
        (self.root / path).write_text(text)
        self.git("add", path)
        self.git("commit", "--quiet", "-m", message)

    def test_replays_child_commits_on_the_exact_new_parent(self):
        self.commit("child.txt", "child", "child")
        child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "--detach", self.base)
        self.commit("parent.txt", "parent", "parent")
        parent = self.git("rev-parse", "HEAD")
        helper = load_script()

        rebased = helper.rebase_branch(self.root, self.base, parent, child)

        self.assertEqual(self.git("rev-parse", f"{rebased}^"), parent)
        self.assertEqual(self.git("show", f"{rebased}:child.txt"), "child")

    def test_reconciles_from_a_freshly_initialized_runner_repository(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")

        runner = self.root / "runner"
        runner.mkdir()
        helper.git(runner, "init", "--quiet")
        helper.git(runner, "config", "user.name", "Test")
        helper.git(runner, "config", "user.email", "test@example.invalid")
        helper.git(runner, "remote", "add", "origin", str(remote))
        helper.git(runner, "fetch", "--no-tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "feature", "head_sha": head}}
        helper.refresh_refs(runner, prs)
        original_git = helper.git

        def git_with_checkout_failure(repo, *args, **kwargs):
            if args[0] == "checkout":
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="checkout failed")

            return original_git(repo, *args, **kwargs)

        with (
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
            patch.object(helper, "git", side_effect=git_with_checkout_failure),
        ):
            messages, failed = helper.reconcile(runner, "owner/repo", prs, state, self.root / "state.json")

        self.assertTrue(failed)
        self.assertIn("Could not check out PR head", messages[0])
        self.assertEqual(helper.observed(runner, "feature"), head)

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr"):
            messages, failed = helper.reconcile(runner, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed, messages)
        updated = helper.observed(runner, "feature")
        self.assertEqual(helper.git(runner, "rev-parse", f"{updated}^").stdout.strip(), base)
        self.assertEqual(helper.git(runner, "show", f"{updated}:feature.txt").stdout.strip(), "feature")

    def test_conflict_fails_without_leaving_a_rebase_in_progress(self):
        self.commit("base.txt", "child", "child")
        child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "--detach", self.base)
        self.commit("base.txt", "parent", "parent")
        parent = self.git("rev-parse", "HEAD")
        helper = load_script()

        with self.assertRaises(helper.RebaseError):
            helper.rebase_branch(self.root, self.base, parent, child)

        self.assertFalse((self.root / ".git/rebase-merge").exists())
        self.assertFalse((self.root / ".git/rebase-apply").exists())

    def test_rebase_errors_without_conflicts_are_operational_failures(self):
        helper = load_script()
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        original_git = helper.git

        def failed_rebase(repo, *args, **kwargs):
            if args[0] == "rebase" and args[1] != "--abort":
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="unexpected git error")

            return original_git(repo, *args, **kwargs)

        with patch.object(helper, "git", side_effect=failed_rebase):
            with self.assertRaises(helper.RebaseError) as error:
                helper.rebase_branch(self.root, self.base, self.base, head)

        self.assertNotIsInstance(error.exception, helper.RebaseNeedsAttention)
        self.assertIn("without a content conflict", str(error.exception))

    def test_stack_rebases_parent_then_child_using_recorded_tips(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "parent")
        self.commit("parent.txt", "parent", "parent")
        old_parent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "child")
        self.commit("child.txt", "child", "child")
        old_child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        new_base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "parent", "child")
        prs = [
            {"number": 2, "base_ref": "parent", "base_sha": old_parent,
             "head_ref": "child", "head_sha": old_child},
            {"number": 1, "base_ref": "master", "base_sha": new_base,
             "head_ref": "parent", "head_sha": old_parent},
        ]
        state = {
            "1": {"base_ref": "master", "base_sha": self.base,
                  "head_ref": "parent", "head_sha": old_parent},
            "2": {"base_ref": "parent", "base_sha": old_parent,
                  "head_ref": "child", "head_sha": old_child},
        }

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr"):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed, messages)
        new_parent = helper.observed(self.root, "parent")
        new_child = helper.observed(self.root, "child")
        self.assertEqual(self.git("rev-parse", f"{new_parent}^"), new_base)
        self.assertEqual(self.git("rev-parse", f"{new_child}^"), new_parent)
        self.assertEqual(self.git("show", f"{new_child}:child.txt"), "child")
        self.assertEqual(self.git("show", f"{new_child}:parent.txt"), "parent")

    def test_stack_uses_recovered_parent_boundary_before_recorded_child(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "parent")
        self.commit("parent.txt", "parent", "parent")
        old_parent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "child")
        self.commit("child.txt", "child", "child")
        old_child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        new_base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "parent", "child")
        prs = [
            {"number": 2, "base_ref": "parent", "base_sha": old_parent,
             "head_ref": "child", "head_sha": old_child},
            {"number": 1, "base_ref": "master", "base_sha": new_base,
             "head_ref": "parent", "head_sha": old_parent},
        ]
        state = {"2": {"base_ref": "parent", "base_sha": old_parent,
                       "head_ref": "child", "head_sha": old_child}}
        run = {
            "id": 101,
            "event": "pull_request",
            "head_branch": "parent",
            "head_sha": old_parent,
            "repository": {"id": 42},
            "head_repository": {"id": 42},
            "pull_requests": [{
                "number": 1,
                "head": {"ref": "parent", "sha": old_parent, "repo": {"id": 42}},
                "base": {"ref": "master", "sha": self.base, "repo": {"id": 42}},
            }],
        }
        responses = [{"id": 42}, [{"total_count": 1, "workflow_runs": [run]}]]

        with (
            patch.object(helper, "api", side_effect=responses),
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
        ):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed, messages)
        new_parent = helper.observed(self.root, "parent")
        new_child = helper.observed(self.root, "child")
        self.assertEqual(self.git("rev-parse", f"{new_parent}^"), new_base)
        self.assertEqual(self.git("rev-parse", f"{new_child}^"), new_parent)
        self.assertEqual(self.git("show", f"{new_child}:child.txt"), "child")

    def test_unknown_boundary_never_pushes_a_stale_branch(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        self.commit("other-feature.txt", "other", "other feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]

        responses = [{"id": 42}, [{"total_count": 0, "workflow_runs": []}]]

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "api", side_effect=responses):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

        self.assertFalse(failed)
        self.assertIn("needs manual attention", messages[0])
        self.assertIn("no trusted previous base snapshot", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), head)

    def test_stale_branch_recovers_a_verified_workflow_boundary(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        run = {
            "id": 101,
            "event": "pull_request",
            "head_branch": "feature",
            "head_sha": head,
            "repository": {"id": 42},
            "head_repository": {"id": 42},
            "pull_requests": [{
                "number": 1,
                "head": {"ref": "feature", "sha": head, "repo": {"id": 42}},
                "base": {"ref": "master", "sha": self.base, "repo": {"id": 42}},
            }],
        }
        responses = [{"id": 42}, [{"total_count": 1, "workflow_runs": [run]}]]

        with (
            patch.object(helper, "api", side_effect=responses),
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
        ):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

        self.assertFalse(failed, messages)
        updated = helper.observed(self.root, "feature")
        self.assertEqual(self.git("rev-parse", f"{updated}^"), base)
        self.assertEqual(self.git("show", f"{updated}:feature.txt"), "feature")

    def test_single_commit_recovers_without_a_usable_historical_boundary(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature-event")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("branch", "feature-none")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature-event", "feature-none")
        prs = [
            {"number": 1, "base_ref": "master", "base_sha": base,
             "head_ref": "feature-event", "head_sha": head},
            {"number": 2, "base_ref": "master", "base_sha": base,
             "head_ref": "feature-none", "head_sha": head},
        ]
        run = {
            "id": 101,
            "event": "pull_request",
            "head_branch": "feature-event",
            "head_sha": head,
            "repository": {"id": 42},
            "head_repository": {"id": 42},
            "pull_requests": [{
                "number": 1,
                "head": {"ref": "feature-event", "sha": head, "repo": {"id": 42}},
                "base": {"ref": "master", "sha": base, "repo": {"id": 42}},
            }],
        }
        responses = [
            {"id": 42}, [{"total_count": 1, "workflow_runs": [run]}],
            {"id": 42}, [{"total_count": 0, "workflow_runs": []}],
        ]
        wrong_head = deepcopy(run)
        wrong_head["pull_requests"][0]["head"]["sha"] = "a" * 40
        unrelated_base = deepcopy(run)
        unrelated_base["pull_requests"][0]["base"]["sha"] = head
        missing_id = deepcopy(run)
        del missing_id["id"]
        conflicting = deepcopy(run)
        conflicting["id"] = 102
        conflicting["pull_requests"][0]["base"]["sha"] = self.base
        invalid_responses = {
            "wrong head": [{"id": 42}, [{"total_count": 1, "workflow_runs": [wrong_head]}]],
            "historical base outside current base": [
                {"id": 42}, [{"total_count": 1, "workflow_runs": [unrelated_base]}],
            ],
            "missing run ID": [{"id": 42}, [{"total_count": 1, "workflow_runs": [missing_id]}]],
            "conflicting bases": [{"id": 42}, [{"total_count": 2, "workflow_runs": [run, conflicting]}]],
            "API failure": [helper.RebaseError("API unavailable")],
        }

        for label, invalid in invalid_responses.items():
            with self.subTest(label=label), patch.object(helper, "api", side_effect=invalid):
                messages, failed = helper.reconcile(self.root, "owner/repo", prs[:1], {}, self.root / "state.json")

            self.assertEqual(failed, label != "historical base outside current base", messages)
            self.assertIn(
                "needs manual attention" if label == "historical base outside current base" else "failed",
                messages[0],
            )
            self.assertEqual(helper.observed(self.root, "feature-event"), head)

        invalid_state = {"1": {"base_ref": "master", "base_sha": self.base,
                               "head_ref": "feature-event", "head_sha": base}}

        with patch.object(helper, "api", side_effect=AssertionError("unexpected recovery")):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs[:1], invalid_state, self.root / "state.json")

        self.assertFalse(failed, messages)
        self.assertIn("needs manual attention", messages[0])
        self.assertEqual(helper.observed(self.root, "feature-event"), head)

        with (
            patch.object(helper, "api", side_effect=responses),
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
        ):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

        self.assertFalse(failed, messages)

        for branch in ("feature-event", "feature-none"):
            updated = helper.observed(self.root, branch)
            self.assertEqual(self.git("rev-parse", f"{updated}^"), base)
            self.assertEqual(self.git("show", f"{updated}:feature.txt"), "feature")

    def test_single_commit_boundary_rejects_multiple_commits_and_merge_heads(self):
        helper = load_script()
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        feature = self.git("rev-parse", "HEAD")
        self.commit("other.txt", "other", "other")
        multiple = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "merge", self.base)
        self.git("merge", "--quiet", "--no-ff", feature, "-m", "merge")
        merge = self.git("rev-parse", "HEAD")

        self.assertEqual(helper.single_commit_boundary(self.root, feature, merge), None)
        self.assertEqual(helper.single_commit_boundary(self.root, self.base, multiple), None)
        self.assertEqual(helper.single_commit_boundary(self.root, self.base, feature), self.base)

    def test_single_commit_fallback_does_not_push_on_conflict(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("base.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("base.txt", "new base", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        responses = [{"id": 42}, [{"total_count": 0, "workflow_runs": []}]]

        with patch.object(helper, "api", side_effect=responses), patch.object(helper, "protected", return_value=False):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

        self.assertFalse(failed)
        self.assertIn("needs manual attention", messages[0])
        self.assertIn("manual conflict resolution", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), head)

    def test_unverified_workflow_history_never_updates_a_stale_branch(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("historic.txt", "historic", "historic")
        feature_ancestor = self.git("rev-parse", "HEAD")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        run = {
            "id": 101,
            "event": "pull_request",
            "head_branch": "feature",
            "head_sha": head,
            "repository": {"id": 42},
            "head_repository": {"id": 42},
            "pull_requests": [{
                "number": 1,
                "head": {"ref": "feature", "sha": head, "repo": {"id": 42}},
                "base": {"ref": "master", "sha": self.base, "repo": {"id": 42}},
            }],
        }

        wrong_repository = deepcopy(run)
        wrong_repository["pull_requests"][0]["head"]["repo"]["id"] = 43
        wrong_head = deepcopy(run)
        wrong_head["pull_requests"][0]["head"]["sha"] = "a" * 40
        wrong_ref = deepcopy(run)
        wrong_ref["pull_requests"][0]["base"]["ref"] = "other"
        nonancestor_head = deepcopy(run)
        nonancestor_head["pull_requests"][0]["base"]["sha"] = base
        nonancestor_base = deepcopy(run)
        nonancestor_base["pull_requests"][0]["base"]["sha"] = feature_ancestor
        conflicting = deepcopy(run)
        conflicting["id"] = 102
        conflicting["pull_requests"][0]["base"]["sha"] = feature_ancestor
        empty_association = deepcopy(run)
        empty_association["pull_requests"] = []
        missing_id = deepcopy(run)
        del missing_id["id"]

        cases = {
            "wrong repository": [{"total_count": 1, "workflow_runs": [wrong_repository]}],
            "wrong head": [{"total_count": 1, "workflow_runs": [wrong_head]}],
            "retargeted": [{"total_count": 1, "workflow_runs": [wrong_ref]}],
            "base not in head": [{"total_count": 1, "workflow_runs": [nonancestor_head]}],
            "base not in current base": [{"total_count": 1, "workflow_runs": [nonancestor_base]}],
            "conflicting bases": [{"total_count": 2, "workflow_runs": [run, conflicting]}],
            "missing association": [{"total_count": 1, "workflow_runs": [empty_association]}],
            "missing run ID": [{"total_count": 1, "workflow_runs": [missing_id]}],
            "truncated": [{"total_count": 2, "workflow_runs": [run]}],
            "search limit": [{"total_count": 1000, "workflow_runs": [run]}],
            "duplicate pages": [
                {"total_count": 2, "workflow_runs": [run]},
                {"total_count": 2, "workflow_runs": [run]},
            ],
        }

        for label, pages in cases.items():
            with (
                self.subTest(label=label),
                patch.object(helper, "api", side_effect=[{"id": 42}, pages]),
                patch.object(helper, "protected", return_value=False),
                patch.object(helper, "assert_live_pr"),
            ):
                messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

                attention = label in ("base not in head", "base not in current base")
                self.assertEqual(failed, not attention, messages)
                self.assertIn("needs manual attention" if attention else "failed", messages[0])
                self.assertEqual(helper.observed(self.root, "feature"), head)

        with patch.object(helper, "api", side_effect=helper.RebaseError("API unavailable")):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, self.root / "state.json")

        self.assertTrue(failed, messages)
        self.assertIn("API unavailable", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), head)

        invalid_state = {"1": {"base_ref": "master", "base_sha": self.base,
                               "head_ref": "feature", "head_sha": base}}

        with patch.object(helper, "api", side_effect=AssertionError("unexpected recovery")):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, invalid_state, self.root / "state.json")

        self.assertFalse(failed, messages)
        self.assertIn("needs manual attention", messages[0])
        self.assertIn("previous base boundary cannot be verified", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), head)

    def test_recorded_snapshot_enables_a_later_rebase(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": self.base,
                "head_ref": "feature", "head_sha": head}]
        state_path = self.root / "state.json"

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr"):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, {}, state_path)

            self.assertFalse(failed, messages)
            saved = json.loads(state_path.read_text())["prs"]
            self.git("checkout", "--quiet", "master")
            self.commit("new-base.txt", "new", "new base")
            base = self.git("rev-parse", "HEAD")
            self.git("push", "--quiet", "origin", "master")
            prs[0]["base_sha"] = base
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, saved, state_path)

        self.assertFalse(failed, messages)
        updated = helper.observed(self.root, "feature")
        self.assertEqual(self.git("rev-parse", f"{updated}^"), base)
        self.assertEqual(json.loads(state_path.read_text())["prs"]["1"]["base_sha"], base)

    def test_retargeted_child_uses_recorded_parent_if_it_was_merged(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "parent")
        self.commit("parent.txt", "parent", "parent")
        parent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "child")
        self.commit("child.txt", "child", "child")
        child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("other.txt", "other", "other")
        self.git("merge", "--quiet", "--no-ff", "parent", "-m", "merge parent")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "child")
        prs = [{"number": 2, "base_ref": "master", "base_sha": base,
                "head_ref": "child", "head_sha": child}]
        state = {"2": {"base_ref": "parent", "base_sha": parent,
                       "head_ref": "child", "head_sha": child}}

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr"):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed, messages)
        updated = helper.observed(self.root, "child")
        self.assertEqual(self.git("rev-parse", f"{updated}^"), base)
        self.assertEqual(self.git("show", f"{updated}:child.txt"), "child")

    def test_base_sha_comes_from_remote_not_stale_pr_metadata(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        self.git("fetch", "--quiet", "origin")
        prs = [{"number": 1, "base_ref": "master", "base_sha": self.base,
                "head_ref": "feature", "head_sha": head}]

        helper.refresh_refs(self.root, prs)

        self.assertEqual(prs[0]["base_sha"], base)
        self.assertEqual(prs[0]["head_sha"], head)

    def test_merge_commits_are_not_automatically_replayed(self):
        self.git("checkout", "--quiet", "-b", "parent")
        self.commit("parent.txt", "parent", "parent")
        self.git("checkout", "--quiet", "-b", "child", self.base)
        self.commit("child.txt", "child", "child")
        self.git("merge", "--quiet", "--no-ff", "parent", "-m", "merge")
        head = self.git("rev-parse", "HEAD")
        helper = load_script()

        with self.assertRaisesRegex(helper.RebaseError, "merge commits"):
            helper.rebase_branch(self.root, self.base, head, head)

    def test_signed_commits_are_not_automatically_replayed(self):
        self.commit("child.txt", "child", "child")
        raw = self.git("cat-file", "commit", "HEAD")
        signed = raw.replace("\n\n", "\ngpgsig fixture-signature\n\n", 1)
        result = subprocess.run(
            ["git", "-C", str(self.root), "hash-object", "-t", "commit", "-w", "--stdin"],
            input=signed, capture_output=True, text=True, check=True,
            env={"PATH": os.environ["PATH"], "HOME": str(self.root),
                 "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        )
        head = result.stdout.strip()
        helper = load_script()

        self.assertEqual(helper.single_commit_boundary(self.root, self.base, head), self.base)

        with self.assertRaisesRegex(helper.RebaseError, "signed commits"):
            helper.rebase_branch(self.root, self.base, self.base, head)

        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("branch", "signed-feature", head)
        self.git("checkout", "--quiet", "--detach", self.base)
        self.commit("new-base.txt", "new base", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", f"{base}:refs/heads/master", "signed-feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "signed-feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "signed-feature", "head_sha": head}}

        with patch.object(helper, "protected", return_value=False):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed)
        self.assertIn("needs manual attention: PR history contains signed commits", messages[0])
        self.assertEqual(helper.observed(self.root, "signed-feature"), head)

    def test_rebase_does_not_run_repository_hooks(self):
        self.commit("child.txt", "child", "child")
        child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "--detach", self.base)
        self.commit("parent.txt", "parent", "parent")
        parent = self.git("rev-parse", "HEAD")
        hook = self.root / ".git/hooks/pre-rebase"
        marker = self.root / "hook-ran"
        hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        hook.chmod(0o755)
        helper = load_script()

        helper.rebase_branch(self.root, self.base, parent, child)

        self.assertFalse(marker.exists())

    def test_protected_head_is_never_pushed(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "feature", "head_sha": head}}

        for protections in ([True], [False, True]):
            with self.subTest(protections=protections), patch.object(helper, "protected", side_effect=protections):
                messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

            self.assertFalse(failed)
            self.assertIn("needs manual attention", messages[0])
            self.assertIn("protected", messages[0])
            self.assertEqual(helper.observed(self.root, "feature"), head)

        for info in ({"protected": "false"}, {"protected": []}, {}, None):
            for late in (False, True):
                responses = [{"protected": False}, []] if late else []
                responses.extend([info, []])

                with (
                    self.subTest(info=info, late=late),
                    patch.object(helper, "api", side_effect=responses),
                    patch.object(helper, "assert_live_pr"),
                ):
                    messages, failed = helper.reconcile(
                        self.root, "owner/repo", prs, state, self.root / "state.json",
                    )

                self.assertTrue(failed)
                self.assertIn("failed: malformed branch protection metadata", messages[0])
                self.assertEqual(helper.observed(self.root, "feature"), head)

    def test_concurrent_head_update_is_not_overwritten(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "concurrent")
        self.commit("concurrent.txt", "concurrent", "concurrent")
        concurrent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("new-base.txt", "new", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "feature", "head_sha": head}}
        original_git = helper.git

        def git_with_race(repo, *args, **kwargs):
            if args[0] == "push":
                self.git("push", "--quiet", "origin", f"{concurrent}:refs/heads/feature")

            return original_git(repo, *args, **kwargs)

        with (
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
            patch.object(helper, "git", side_effect=git_with_race),
        ):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertTrue(failed)
        self.assertIn("head branch changed", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), concurrent)

    def test_base_change_during_pr_recheck_prevents_the_push(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("base-one.txt", "one", "base one")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "later-base")
        self.commit("base-two.txt", "two", "base two")
        later = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "feature", "head_sha": head}}

        def move_base(*_args):
            self.git("push", "--quiet", "origin", f"{later}:refs/heads/master")

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr", move_base):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertTrue(failed)
        self.assertIn("base branch changed", messages[0])
        self.assertEqual(helper.observed(self.root, "feature"), head)

    def test_base_change_during_push_is_reported_as_partial_update(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit("feature.txt", "feature", "feature")
        head = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("base-one.txt", "one", "base one")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "later-base")
        self.commit("base-two.txt", "two", "base two")
        later = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "feature")
        prs = [{"number": 1, "base_ref": "master", "base_sha": base,
                "head_ref": "feature", "head_sha": head}]
        state = {"1": {"base_ref": "master", "base_sha": self.base,
                       "head_ref": "feature", "head_sha": head}}
        original_git = helper.git

        def git_with_race(repo, *args, **kwargs):
            result = original_git(repo, *args, **kwargs)

            if args[0] == "push" and result.returncode == 0:
                self.git("push", "--quiet", "origin", f"{later}:refs/heads/master")

            return result

        with (
            patch.object(helper, "protected", return_value=False),
            patch.object(helper, "assert_live_pr"),
            patch.object(helper, "git", side_effect=git_with_race),
        ):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertTrue(failed)
        self.assertIn("rebased, but base branch changed", messages[0])
        self.assertNotEqual(helper.observed(self.root, "feature"), head)

    def test_conflicting_parent_stops_its_child(self):
        helper = load_script()
        remote = self.root / "remote.git"
        self.git("init", "--bare", "--quiet", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("checkout", "--quiet", "-b", "parent")
        self.commit("base.txt", "parent", "parent")
        parent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "-b", "child")
        self.commit("child.txt", "child", "child")
        child = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.git("checkout", "--quiet", "-b", "independent")
        self.commit("independent.txt", "independent", "independent")
        independent = self.git("rev-parse", "HEAD")
        self.git("checkout", "--quiet", "master")
        self.commit("base.txt", "new base", "new base")
        base = self.git("rev-parse", "HEAD")
        self.git("push", "--quiet", "origin", "master", "parent", "child", "independent")
        prs = [
            {"number": 1, "base_ref": "master", "base_sha": base,
             "head_ref": "parent", "head_sha": parent},
            {"number": 2, "base_ref": "parent", "base_sha": parent,
             "head_ref": "child", "head_sha": child},
            {"number": 3, "base_ref": "master", "base_sha": base,
             "head_ref": "independent", "head_sha": independent},
        ]
        state = {
            "1": {"base_ref": "master", "base_sha": self.base,
                  "head_ref": "parent", "head_sha": parent},
            "2": {"base_ref": "parent", "base_sha": parent,
                  "head_ref": "child", "head_sha": child},
            "3": {"base_ref": "master", "base_sha": self.base,
                  "head_ref": "independent", "head_sha": independent},
        }

        with patch.object(helper, "protected", return_value=False), patch.object(helper, "assert_live_pr"):
            messages, failed = helper.reconcile(self.root, "owner/repo", prs, state, self.root / "state.json")

        self.assertFalse(failed, messages)
        self.assertIn("manual conflict resolution", messages[0])
        self.assertIn("parent was not updated", messages[1])
        self.assertIn("needs manual attention", messages[0])
        self.assertEqual(helper.observed(self.root, "parent"), parent)
        self.assertEqual(helper.observed(self.root, "child"), child)
        updated = helper.observed(self.root, "independent")
        self.assertEqual(self.git("rev-parse", f"{updated}^"), base)


if __name__ == "__main__":
    unittest.main()
