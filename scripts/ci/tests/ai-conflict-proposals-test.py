#!/usr/bin/env python3
"""Exercise conflict selection and publication guards without external writes."""

#
# Usage:
#   From the repository root inside the PHP development container:
#     python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/ai-conflict-proposals-test.py
#
# Callers:
#   Scripts:
#     - `scripts/checks/lint-workflows.sh`.
#

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import unittest
from unittest.mock import call, patch


SCRIPT = Path(__file__).resolve().parents[1] / "ai-conflict-proposals.py"
SPEC = importlib.util.spec_from_file_location("ai_conflict_proposals", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

REPOSITORY = "owner/repository"
BASE = "a" * 40
HEAD = "b" * 40


def pr(number: int = 1, mergeable: bool | None = False) -> dict[str, Any]:
    return {
        "number": number, "state": "open", "draft": False, "mergeable": mergeable,
        "head": {"ref": f"feature-{number}", "sha": HEAD, "repo": {"full_name": REPOSITORY}},
        "base": {"ref": "master", "sha": BASE, "repo": {"full_name": REPOSITORY}},
    }


class ConflictProposalTest(unittest.TestCase):
    def test_selects_first_unreported_conflict(self):
        first, second = pr(1), pr(2)
        comment = {
            "user": {"login": "github-actions[bot]"},
            "body": MODULE.marker(first) + "\n",
        }
        metadata = {**first, "base": {**first["base"], "sha": "c" * 40}}
        responses: list[object] = [[first, second], metadata, [[comment]], second, [[]]]

        with (
            patch.object(MODULE.REBASE, "api", side_effect=responses),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
        ):
            self.assertEqual(MODULE.choose_pr(REPOSITORY, "master")["number"], 2)

    def test_user_cannot_forge_processed_marker(self):
        item = pr()
        comment = {"user": {"login": "contributor"}, "body": MODULE.marker(item) + "\n"}

        with (
            patch.object(MODULE.REBASE, "api", side_effect=[[item], item, [[comment]]]),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
        ):
            self.assertEqual(MODULE.choose_pr(REPOSITORY, "master"), item)

    def test_unknown_mergeability_is_not_no_conflicts(self):
        item = pr(mergeable=None)

        with (
            patch.object(MODULE.REBASE, "api", side_effect=[[item], item, item, item]) as api,
            patch.object(MODULE.time, "sleep") as sleep,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "mergeability"):
                MODULE.choose_pr(REPOSITORY, "master")

            self.assertEqual(api.call_count, 4)
            self.assertEqual(sleep.call_args_list, [call(2), call(2)])

    def test_discovery_retries_transient_mergeability(self):
        for mergeable in (False, True):
            with self.subTest(mergeable=mergeable):
                item = pr(mergeable=None)
                resolved = pr(mergeable=mergeable)
                responses: list[object] = [[item], item, resolved]

                if not mergeable:
                    responses.append([[]])

                with (
                    patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_run",
                                           "DEFAULT_BRANCH": "master"}, clear=True),
                    patch.object(MODULE.REBASE, "api", side_effect=responses) as api,
                    patch.object(MODULE.REBASE, "observed", return_value=BASE),
                    patch.object(MODULE.time, "sleep") as sleep,
                    patch.object(MODULE, "output") as output,
                    patch.object(MODULE, "report"),
                ):
                    MODULE.discover(REPOSITORY)
                    values = dict(item.args for item in output.call_args_list)
                    self.assertEqual(json.loads(values["matrix"]),
                                     {"include": [] if mergeable else [{"number": 1}]})
                    self.assertEqual(values["selected"], "false" if mergeable else "true")
                    self.assertEqual(api.call_count, 3 if mergeable else 4)
                    sleep.assert_called_once_with(2)

    def test_unknown_candidate_does_not_block_a_known_conflict(self):
        unknown, conflict = pr(1, mergeable=None), pr(2)

        with (
            patch.object(MODULE.REBASE, "api",
                         side_effect=[[unknown, conflict], unknown, unknown, unknown, conflict, [[]]]),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE.time, "sleep") as sleep,
        ):
            self.assertEqual(MODULE.choose_pr(REPOSITORY, "master"), conflict)
            self.assertEqual(sleep.call_args_list, [call(2), call(2)])

    def test_manual_selection_retries_unknown_mergeability(self):
        unknown, conflict = pr(mergeable=None), pr()

        with (
            patch.object(MODULE.REBASE, "api", side_effect=[unknown, unknown, conflict]) as api,
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE.time, "sleep") as sleep,
        ):
            self.assertEqual(MODULE.choose_pr(REPOSITORY, "master", manual=True, number="1"), conflict)
            self.assertEqual(api.call_count, 3)
            self.assertEqual(sleep.call_args_list, [call(2), call(2)])

    def test_retry_rejects_a_changed_pr_identity(self):
        with (
            patch.object(MODULE.REBASE, "api", side_effect=[pr(mergeable=None), pr(2)]),
            patch.object(MODULE.time, "sleep"),
            patch.object(MODULE.REBASE, "observed") as observed,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "identity changed"):
                MODULE.choose_pr(REPOSITORY, "master", manual=True, number="1")

            observed.assert_not_called()

    def test_discovery_rejects_an_initial_response_for_another_pr(self):
        with (
            patch.object(MODULE.REBASE, "api", side_effect=[[pr(1)], pr(2), [[]]]),
            patch.object(MODULE.REBASE, "observed", return_value=BASE) as observed,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "identity changed"):
                MODULE.choose_pr(REPOSITORY, "master")

            observed.assert_not_called()

    def test_prepare_rejects_an_initial_response_for_another_pr(self):
        with (
            patch.dict(os.environ, {"PR_NUMBER": "1", "DEFAULT_BRANCH": "master"}, clear=True),
            patch.object(MODULE.REBASE, "api", return_value=pr(2, mergeable=True)),
            patch.object(MODULE, "build_context") as build,
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "identity changed"):
                MODULE.prepare(REPOSITORY)

            build.assert_not_called()
            output.assert_not_called()

    def test_retry_rechecks_the_default_branch_target(self):
        unknown, child = pr(mergeable=None), pr()
        child["base"]["ref"] = "feature-2"

        with (
            patch.object(MODULE.REBASE, "api", side_effect=[[unknown], unknown, child]),
            patch.object(MODULE.time, "sleep"),
            patch.object(MODULE.REBASE, "observed") as observed,
        ):
            self.assertIsNone(MODULE.choose_pr(REPOSITORY, "master"))
            observed.assert_not_called()

    def test_forks_and_drafts_are_not_selected(self):
        fork = pr()
        fork["head"]["repo"]["full_name"] = "fork/repository"
        draft = pr(2)
        draft["draft"] = True

        with patch.object(MODULE.REBASE, "api", return_value=[fork, draft]) as api:
            self.assertIsNone(MODULE.choose_pr(REPOSITORY, "master"))
            self.assertEqual(api.call_count, 1)

    def test_malformed_pr_metadata_fails(self):
        with self.assertRaises(MODULE.REBASE.RebaseError):
            MODULE.validate_pr({"number": True}, REPOSITORY)

    def test_exactly_one_known_output_is_required(self):
        item = {"type": "resolve_conflict", "decision": "apply-mechanical",
                "explanation": "Preserve both sections."}
        self.assertEqual(MODULE.read_request({"items": [item]}), item)

        for payload in (
            {"items": [item, item]},
            {"items": []},
            {"items": [{**item, "decision": "push-anyway"}]},
            {"items": [{**item, "explanation": 12}]},
            {"items": [{**item, "number": 999}]},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(MODULE.REBASE.RebaseError):
                    MODULE.read_request(payload)

    def test_live_base_and_head_are_both_required(self):
        item = pr()
        context = {"repository": REPOSITORY, "pr": item}
        metadata = pr()
        metadata["base"]["sha"] = "c" * 40

        with (
            patch.object(MODULE.REBASE, "api", return_value=metadata),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
        ):
            MODULE.assert_current(context)

        for kind in ("base", "head"):
            changed = pr()

            if kind == "head":
                changed["head"]["sha"] = "c" * 40

            with (
                patch.object(MODULE.REBASE, "api", return_value=changed),
                patch.object(MODULE.REBASE, "observed", return_value="c" * 40 if kind == "base" else BASE),
            ):
                with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "changed"):
                    MODULE.assert_current(context)

    def test_allowed_documents_exclude_traversal_and_guidance(self):
        self.assertTrue(MODULE.DOCUMENT.fullmatch("doc/AI_AGENTS_AND_SKILLS.md"))

        for path in ("doc/../AGENTS.md", ".github/agents/agent.md",
                     "doc/link.md/secret", "secrets/key.md", "doc/-../file.md"):
            self.assertIsNone(MODULE.DOCUMENT.fullmatch(path))

    def test_manual_run_selects_one_default_branch_pr_and_leaves_children(self):
        parent = pr(1)
        child = pr(2)
        child["base"]["ref"] = parent["head"]["ref"]
        child["draft"] = True
        fork = pr(3)
        fork["head"]["repo"]["full_name"] = "fork/repository"
        second = pr(4)
        candidates = [child, second, fork, parent]

        def response(endpoint, *, paginate=False):
            if "/pulls?" in endpoint:
                return candidates

            if "/comments?" in endpoint:
                self.assertTrue(paginate)
                return [[]]

            return next(item for item in candidates if endpoint.endswith(f"/{item['number']}"))

        with (
            patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch", "DEFAULT_BRANCH": "master",
                                   "PR_NUMBER": ""}),
            patch.object(MODULE.REBASE, "api", side_effect=response) as api,
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            MODULE.discover(REPOSITORY)
            values = dict(call.args for call in output.call_args_list)
            self.assertEqual(json.loads(values["matrix"]), {"include": [{"number": 1}]})
            self.assertEqual(values["selected"], "true")
            self.assertEqual(api.call_count, 3)

    def test_manual_run_can_retry_a_reported_draft_root(self):
        item = pr()
        item["draft"] = True

        with (
            patch.object(MODULE.REBASE, "api", return_value=item) as api,
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
        ):
            self.assertEqual(MODULE.choose_pr(REPOSITORY, "master", manual=True, number="1"), item)
            api.assert_called_once_with(f"repos/{REPOSITORY}/pulls/1")

    def test_requested_children_and_invalid_pr_numbers_are_rejected(self):
        child = pr(2)
        child["base"]["ref"] = "feature-1"

        with patch.object(MODULE.REBASE, "api", return_value=child):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "stacked children"):
                MODULE.choose_pr(REPOSITORY, "master", manual=True, number="2")

        with patch.object(MODULE.REBASE, "api", return_value=pr(1)):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "identity changed"):
                MODULE.choose_pr(REPOSITORY, "master", manual=True, number="2")

        for manual, number in ((True, "0"), (True, "-1"), (True, "1 2"), (False, "1")):
            with self.subTest(manual=manual, number=number):
                with patch.object(MODULE.REBASE, "api") as api:
                    with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "positive PR number"):
                        MODULE.choose_pr(REPOSITORY, "master", manual=manual, number=number)
                    api.assert_not_called()

    def test_automatic_batch_remains_one_pr(self):
        with (
            patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_run", "DEFAULT_BRANCH": "master"}),
            patch.object(MODULE, "choose_pr", return_value=pr(4)),
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            MODULE.discover(REPOSITORY)
            values = dict(call.args for call in output.call_args_list)
            self.assertEqual(json.loads(values["matrix"]), {"include": [{"number": 4}]})

    def test_manual_run_passes_the_requested_pr_number(self):
        with (
            patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch", "DEFAULT_BRANCH": "master",
                                   "PR_NUMBER": "4175"}),
            patch.object(MODULE, "choose_pr", return_value=pr(4175)) as choose,
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            MODULE.discover(REPOSITORY)
            choose.assert_called_once_with(REPOSITORY, "master", manual=True, number="4175")
            values = dict(call.args for call in output.call_args_list)
            self.assertEqual(json.loads(values["matrix"]), {"include": [{"number": 4175}]})

    def test_no_current_conflict_skips_inference(self):
        with (
            patch.dict(os.environ, {"PR_NUMBER": "1", "DEFAULT_BRANCH": "master"}, clear=True),
            patch.object(MODULE.REBASE, "api", return_value=pr(mergeable=True)),
            patch.object(MODULE, "build_context") as build,
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            MODULE.prepare(REPOSITORY)
            output.assert_called_once_with("selected", "false")
            build.assert_not_called()

    def test_missing_inference_credential_blocks_before_context(self):
        with (
            patch.dict(os.environ, {"PR_NUMBER": "1", "DEFAULT_BRANCH": "master"}, clear=True),
            patch.object(MODULE.REBASE, "api", return_value=pr()),
            patch.object(MODULE, "build_context") as build,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "COPILOT_GITHUB_TOKEN"):
                MODULE.prepare(REPOSITORY)
            build.assert_not_called()

    def test_prepare_pins_live_base_instead_of_pr_metadata_snapshot(self):
        item = pr()
        item["base"]["sha"] = "c" * 40

        with (
            patch.dict(os.environ, {"PR_NUMBER": "1", "DEFAULT_BRANCH": "master",
                                   "COPILOT_GITHUB_TOKEN": "fixture"}, clear=True),
            patch.object(MODULE.REBASE, "api", return_value=item),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE.REBASE, "git", return_value=subprocess.CompletedProcess([], 0, BASE + "\n")),
            patch.object(MODULE, "build_context", return_value={"reason": "fixture"}) as build,
            patch.object(MODULE, "temporary", return_value=Path("/unused")),
            patch.object(MODULE, "write_json"),
            patch.object(MODULE, "output"),
            patch.object(MODULE, "report"),
        ):
            MODULE.prepare(REPOSITORY)
            self.assertEqual(build.call_args.args[1]["base"]["sha"], BASE)
            self.assertEqual(item["base"]["sha"], "c" * 40)

    def test_prepare_never_resolves_a_stacked_child(self):
        child = pr(2)
        child["base"]["ref"] = "feature-1"

        with (
            patch.dict(os.environ, {"PR_NUMBER": "2", "DEFAULT_BRANCH": "master",
                                   "MANUAL_RUN": "true"}, clear=True),
            patch.object(MODULE.REBASE, "api", return_value=child),
            patch.object(MODULE, "build_context") as build,
            patch.object(MODULE, "output") as output,
            patch.object(MODULE, "report"),
        ):
            MODULE.prepare(REPOSITORY)
            output.assert_called_once_with("selected", "false")
            build.assert_not_called()

    def test_failed_documentation_validation_never_pushes(self):
        state = {
            "context": {"repository": REPOSITORY, "pr": pr()},
            "request": {"type": "resolve_conflict", "decision": "apply-mechanical",
                        "explanation": "Preserve both additions."},
            "publish": True, "new_head": HEAD,
        }
        with (
            patch.dict(os.environ, {"RUNNER_TEMP": "/tmp", "DOCUMENTATION_RESULT": "failure"}, clear=True),
            patch.object(MODULE, "read_json", return_value=state),
            patch.object(MODULE.REBASE, "api", return_value=pr()),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE.REBASE, "git") as git,
            patch.object(MODULE.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "validation"):
                MODULE.publish(REPOSITORY)
            git.assert_not_called()
            run.assert_not_called()

    def test_decision_comment_uses_trusted_pr_and_never_updates_branch(self):
        state = {
            "context": {"repository": REPOSITORY, "pr": pr()},
            "request": {"type": "resolve_conflict", "decision": "needs-decision",
                        "explanation": "The two requirements conflict. Which behavior is intended?"},
            "publish": False, "new_head": None,
        }

        def comment_response(*args, **kwargs):
            body = json.loads(kwargs["input"])["body"]
            return subprocess.CompletedProcess(args[0], 0, json.dumps({"id": 1, "body": body}))

        with (
            patch.dict(os.environ, {"RUNNER_TEMP": "/tmp", "GITHUB_RUN_ID": "123"}, clear=True),
            patch.object(MODULE, "read_json", return_value=state),
            patch.object(MODULE.REBASE, "api", return_value=pr()),
            patch.object(MODULE.REBASE, "observed", return_value=BASE),
            patch.object(MODULE.REBASE, "git") as git,
            patch.object(MODULE.subprocess, "run", side_effect=comment_response) as run,
            patch.object(MODULE, "report"),
        ):
            MODULE.publish(REPOSITORY)
            git.assert_not_called()
            self.assertIn(f"repos/{REPOSITORY}/issues/1/comments", run.call_args.args[0])
            self.assertIn("No branch update was made", json.loads(run.call_args.kwargs["input"])["body"])

    def test_stale_publication_never_pushes_or_comments(self):
        changed = pr()
        changed["head"]["sha"] = "c" * 40
        state = {
            "context": {"repository": REPOSITORY, "pr": pr()},
            "request": {"type": "resolve_conflict", "decision": "apply-mechanical",
                        "explanation": "Preserve both additions."},
            "publish": True, "new_head": HEAD,
        }

        with (
            patch.dict(os.environ, {"RUNNER_TEMP": "/tmp", "DOCUMENTATION_RESULT": "success"}),
            patch.object(MODULE, "read_json", return_value=state),
            patch.object(MODULE.REBASE, "api", return_value=changed),
            patch.object(MODULE.REBASE, "git") as git,
            patch.object(MODULE.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "changed"):
                MODULE.publish(REPOSITORY)
            git.assert_not_called()
            run.assert_not_called()

    def test_real_isolated_rebase_preserves_both_document_additions(self):
        base_text = (SCRIPT.parents[2] / "doc/AI_AGENTS_AND_SKILLS.md").read_text()
        reading = next(line for line in base_text.splitlines() if line.startswith("## Reading the outcome"))
        entry = "    * [Reading the outcome](#reading-the-outcome)"

        def add_section(title: str, anchor: str) -> str:
            block = (
                reading.replace("Reading the outcome", title) + "\n\n"
                f'<a id="{anchor}"></a>\n\n{title} content.\n\n'
            )
            return base_text.replace(entry, f"    * [{title}](#{anchor})\n" + entry).replace(reading, block + reading)

        ours = add_section("Current addition", "current-addition")
        theirs = add_section("Incoming addition", "incoming-addition")
        merged = MODULE.POLICY.merge_document(base_text, ours, theirs)
        self.assertIsNotNone(merged)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            git = MODULE.REBASE.git
            git(source, "init", "--quiet", "--initial-branch=master")
            git(source, "config", "user.name", "Fixture")
            git(source, "config", "user.email", "fixture@example.invalid")
            git(source, "remote", "add", "origin", str(source))
            path = "doc/AI_AGENTS_AND_SKILLS.md"
            (source / "doc").mkdir()
            (source / path).write_text(base_text)
            git(source, "add", "--", path)
            git(source, "commit", "--quiet", "-m", "Initial document")
            boundary = git(source, "rev-parse", "HEAD").stdout.strip()
            git(source, "checkout", "--quiet", "-b", "feature-1")
            (source / path).write_text(theirs)
            git(source, "commit", "--quiet", "-am", "Incoming document addition")
            head = git(source, "rev-parse", "HEAD").stdout.strip()
            git(source, "checkout", "--quiet", "master")
            (source / path).write_text(ours)
            git(source, "commit", "--quiet", "-am", "Current document addition")
            base = git(source, "rev-parse", "HEAD").stdout.strip()
            item = pr()
            item["head"]["sha"], item["base"]["sha"] = head, base
            context = {
                "repository": REPOSITORY, "pr": item, "boundary": boundary,
                "source_sha": base, "documents": {
                    path: {"base": base_text, "ours": ours, "theirs": theirs, "resolution": merged},
                },
            }

            def local_git(repo, *args, **kwargs):
                if args[:3] == ("remote", "add", "origin"):
                    args = (*args[:3], str(source))
                if args and args[0] == "push":
                    self.fail("The candidate phase must never push")
                return git(repo, *args, **kwargs)

            with (
                patch.object(MODULE.Path, "cwd", return_value=source),
                patch.object(MODULE, "temporary", return_value=root / "job"),
                patch.object(MODULE.REBASE, "git", side_effect=local_git),
                patch.object(MODULE.REBASE, "protected", return_value=False),
            ):
                new_head = MODULE.rebase_candidate(context)

            candidate = root / "job/rebase"
            self.assertEqual(git(candidate, "show", f"{new_head}:{path}").stdout, merged)
            self.assertEqual(git(candidate, "rev-parse", f"{new_head}^").stdout.strip(), base)
            self.assertEqual(git(candidate, "show", "--format=%s", "--no-patch", new_head).stdout.strip(),
                             "Incoming document addition")
            self.assertEqual((source / path).read_text(), merged)

            state = {
                "context": context,
                "request": {"type": "resolve_conflict", "decision": "apply-mechanical",
                            "explanation": "Preserve both document additions."},
                "publish": True, "new_head": new_head,
            }
            metadata = {**item, "base": {**item["base"], "sha": boundary}}
            native_run = subprocess.run
            comments = []
            pushes = []
            reject_push = True

            def publish_git(repo, *args, **kwargs):
                if args and args[0] == "push":
                    pushes.append(args)

                    if reject_push:
                        return subprocess.CompletedProcess(args, 1, "", "stale lease")

                return git(repo, *args, **kwargs)

            def publish_run(command, **kwargs):
                if command[:2] == ["gh", "api"]:
                    body = json.loads(kwargs["input"])["body"]
                    comments.append(body)
                    return subprocess.CompletedProcess(command, 0, json.dumps({"id": 1, "body": body}))

                return native_run(command, **kwargs)

            with (
                patch.dict(os.environ, {"DOCUMENTATION_RESULT": "success", "REBASE_TOKEN": "fixture",
                                        "GITHUB_RUN_ID": "123"}),
                patch.object(MODULE.Path, "cwd", return_value=source),
                patch.object(MODULE, "temporary", return_value=root / "job"),
                patch.object(MODULE, "read_json", return_value=state),
                patch.object(MODULE.REBASE, "api", return_value=metadata),
                patch.object(MODULE, "open_prs", return_value=[item]),
                patch.object(MODULE.REBASE, "protected", return_value=False),
                patch.object(MODULE.REBASE, "git", side_effect=publish_git),
                patch.object(MODULE.subprocess, "run", side_effect=publish_run),
                patch.object(MODULE, "report"),
            ):
                with self.assertRaisesRegex(MODULE.REBASE.RebaseError, "no retry"):
                    MODULE.publish(REPOSITORY)

                self.assertEqual(len(pushes), 1)
                self.assertEqual(comments, [])
                self.assertIsNone(MODULE.REBASE.GIT_AUTH)
                reject_push = False
                MODULE.publish(REPOSITORY)

            self.assertEqual(pushes[-1], (
                "push", f"--force-with-lease=refs/heads/feature-1:{head}",
                "origin", f"{new_head}:refs/heads/feature-1",
            ))
            self.assertEqual(git(source, "rev-parse", "feature-1").stdout.strip(), new_head)
            self.assertEqual(len(comments), 1)
            self.assertIn(f"Updated head: `{new_head}`", comments[0])
            self.assertIsNone(MODULE.REBASE.GIT_AUTH)


if __name__ == "__main__":
    unittest.main()
