#!/usr/bin/env python3
"""Prepare conflict evidence and publish only independently certified resolutions."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#
# Environment:
#   GitHub Actions supplies GH_TOKEN, GITHUB_REPOSITORY, DEFAULT_BRANCH,
#   GITHUB_RUN_ID, RUNNER_TEMP, GITHUB_OUTPUT and GITHUB_STEP_SUMMARY.
#   Preparation requires COPILOT_GITHUB_TOKEN when a PR is selected.
#   Publication requires REBASE_TOKEN for a branch update, never for inference.
#
# Details:
#   The trusted dispatcher calls discover; the reusable workflow calls prepare,
#   verify and publish. Each run selects one default-branch conflict; manual
#   runs can request a specific PR, retry reported conflicts and include drafts.
#   Stacked children remain untouched until they target the default branch.
#   Only provable single unsigned commits changing regular documentation files
#   can be rebased automatically. Resolutions preserve both document versions;
#   agent text cannot select a target or supply executable changes.
#
# Effects:
#   The verification phase creates a runner-local isolated rebase and replaces
#   only certified documentation in the trusted checkout for validation.
#   Publication may update the selected PR branch with an exact-SHA lease and
#   adds an attributed PR comment. It never merges a PR.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/resolve-pr-conflicts.yml`.
#     - `.github/workflows/ai-conflict-proposals.lock.yml`.
#

import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import ModuleType
from typing import Any, NoReturn


def load_script(name: str, filename: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


REBASE = load_script("conflict_rebase", "auto-rebase.py")
POLICY = load_script("conflict_policy", "conflict-resolution-policy.py")
DOCUMENT = re.compile(r"doc/[A-Za-z0-9][A-Za-z0-9_/-]*\.md\Z")
MAX_BYTES = 96 * 1024


def fail(message: str) -> NoReturn:
    raise REBASE.RebaseError(message)


def validate_pr(pr: Any, repository: str) -> None:
    if (
        not isinstance(pr, dict)
        or type(pr.get("number")) is not int
        or pr["number"] <= 0
        or pr.get("state") != "open"
        or type(pr.get("draft")) is not bool
    ):
        fail("Invalid pull request metadata")

    for kind in ("base", "head"):
        ref = pr.get(kind)

        if (
            not isinstance(ref, dict)
            or not isinstance(ref.get("repo"), dict)
            or ref["repo"].get("full_name") != repository
            or not isinstance(ref.get("sha"), str)
            or not REBASE.SHA.fullmatch(ref["sha"])
            or not isinstance(ref.get("ref"), str)
            or not ref["ref"]
            or "\n" in ref["ref"]
        ):
            fail("Invalid pull request branch identity")

    if pr["head"]["ref"] == pr["base"]["ref"]:
        fail("Head and base branches must differ")


def marker(pr: dict[str, Any]) -> str:
    return (
        f"<!-- ai-conflict-resolution:v1 pr={pr['number']} "
        f"base={pr['base']['sha']} head={pr['head']['sha']} -->"
    )


def open_prs(repository: str) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []

    for page in range(1, 11):
        items = REBASE.api(f"repos/{repository}/pulls?state=open&per_page=100&page={page}")

        if not isinstance(items, list) or len(items) > 100:
            fail("Invalid open pull request page")

        for item in items:
            if (
                not isinstance(item, dict)
                or type(item.get("number")) is not int
                or item["number"] <= 0
                or not isinstance(item.get("head"), dict)
                or not isinstance(item.get("base"), dict)
            ):
                fail("Invalid open pull request metadata")

            candidates.append(item)

        if len(items) < 100:
            break
    else:
        fail("Open PR discovery exceeded its limit; results are incomplete")

    if len({pr["number"] for pr in candidates}) != len(candidates):
        fail("Open PR discovery returned duplicate identities")

    return candidates


def same_repository(pr: dict[str, Any], repository: str) -> bool:
    return all(
        isinstance(pr[kind].get("repo"), dict)
        and pr[kind]["repo"].get("full_name") == repository
        for kind in ("base", "head")
    )


def pin_live_base(pr: dict[str, Any]) -> dict[str, Any]:
    return {
        **pr,
        "base": {
            **pr["base"],
            "sha": REBASE.observed(Path.cwd(), pr["base"]["ref"]),
        },
    }


def refresh_mergeability(repository: str, number: int, pr: dict[str, Any]) -> dict[str, Any]:
    for attempt in range(3):
        validate_pr(pr, repository)

        if pr["number"] != number:
            fail("Pull request identity changed while checking mergeability")

        if pr.get("mergeable") is not None:
            break

        if attempt < 2:
            time.sleep(2)
            pr = REBASE.api(f"repos/{repository}/pulls/{number}")

    return pr


def choose_pr(
    repository: str, default_branch: str, *, manual: bool = False, number: str = "",
) -> dict[str, Any] | None:
    if number:
        if not manual or not re.fullmatch(r"[1-9][0-9]*", number):
            fail("Only manual runs can request one positive PR number")

        selected = REBASE.api(f"repos/{repository}/pulls/{number}")
        validate_pr(selected, repository)

        if selected["number"] != int(number):
            fail("The requested PR identity changed")

        if selected["base"]["ref"] != default_branch:
            fail("The requested PR must target the default branch; stacked children are excluded")

        candidates = [selected]
    else:
        candidates = [
            pr for pr in open_prs(repository)
            if same_repository(pr, repository)
            and (manual or pr.get("draft") is not True) and pr["base"].get("ref") == default_branch
        ]

    for candidate in candidates:
        validate_pr(candidate, repository)

    unknown = False

    for candidate in sorted(candidates, key=lambda pr: pr["number"]):
        pr = candidate if number else REBASE.api(f"repos/{repository}/pulls/{candidate['number']}")
        pr = refresh_mergeability(repository, candidate["number"], pr)

        if (pr["draft"] and not manual) or pr["base"]["ref"] != default_branch:
            continue

        if pr.get("mergeable") is None:
            unknown = True
            continue

        if type(pr.get("mergeable")) is not bool:
            fail("Invalid mergeability metadata")

        if pr["mergeable"]:
            continue

        pr = pin_live_base(pr)

        if number:
            return pr

        comments = REBASE.api(
            f"repos/{repository}/issues/{pr['number']}/comments?per_page=100",
            paginate=True,
        )

        if not isinstance(comments, list) or len(comments) > 10:
            fail("Comment discovery is incomplete")

        processed = False

        for page in comments:
            if not isinstance(page, list):
                fail("Invalid comment page")

            for comment in page:
                if (
                    not isinstance(comment, dict)
                    or not isinstance(comment.get("user"), dict)
                    or not isinstance(comment.get("body"), str)
                ):
                    fail("Invalid comment metadata")

                if (
                    comment["user"].get("login") == "github-actions[bot]"
                    and comment["body"].startswith(marker(pr) + "\n")
                ):
                    processed = True

        if not processed:
            return pr

    if unknown:
        fail("GitHub mergeability is still unknown; retry after calculation completes")

    return None


def read_documents(repository: str, commit: str, paths: list[str]) -> dict[str, str]:
    tree = REBASE.api(f"repos/{repository}/git/trees/{commit}?recursive=1")

    if (
        not isinstance(tree, dict)
        or tree.get("truncated") is not False
        or not isinstance(tree.get("tree"), list)
    ):
        fail("Document tree evidence is incomplete")

    entries: dict[str, dict[str, Any]] = {}

    for item in tree["tree"]:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            fail("Invalid document tree entry")

        if item["path"] in paths:
            if item["path"] in entries:
                fail("Duplicate document tree entry")

            entries[item["path"]] = item

    documents: dict[str, str] = {}

    for path in paths:
        item = entries.get(path, {})

        if (
            item.get("mode") != "100644"
            or item.get("type") != "blob"
            or not isinstance(item.get("sha"), str)
            or not REBASE.SHA.fullmatch(item["sha"])
        ):
            raise REBASE.RebaseNeedsAttention("Document is missing or is not a regular file")

        blob = REBASE.api(f"repos/{repository}/git/blobs/{item['sha']}")

        if (
            not isinstance(blob, dict)
            or blob.get("sha") != item["sha"]
            or blob.get("encoding") != "base64"
            or type(blob.get("size")) is not int
            or not 0 <= blob["size"] <= MAX_BYTES
            or not isinstance(blob.get("content"), str)
        ):
            fail("Invalid or oversized document blob")

        try:
            data = base64.b64decode("".join(blob["content"].splitlines()), validate=True)
            content = data.decode("utf-8")
        except (ValueError, UnicodeDecodeError) as error:
            raise REBASE.RebaseError("Invalid document encoding") from error

        if len(data) != blob["size"] or "\0" in content:
            fail("Document blob size or contents are invalid")

        documents[path] = content

    return documents


def build_context(repository: str, pr: dict[str, Any]) -> dict[str, Any]:
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    files = REBASE.api(f"repos/{repository}/pulls/{pr['number']}/files?per_page=100")
    comparison = REBASE.api(f"repos/{repository}/compare/{base}...{head}")

    if (
        not isinstance(files, list)
        or any(not isinstance(item, dict) for item in files)
        or not isinstance(comparison, dict)
        or not isinstance(comparison.get("merge_base_commit"), dict)
        or not isinstance(comparison["merge_base_commit"].get("sha"), str)
        or not REBASE.SHA.fullmatch(comparison["merge_base_commit"]["sha"])
        or type(pr.get("changed_files")) is not int
        or pr["changed_files"] != len(files)
        or len(files) >= 100
    ):
        fail("Conflict evidence is incomplete or malformed")

    boundary = comparison["merge_base_commit"]["sha"]
    identity = {
        key: pr[key] for key in ("number", "state", "draft", "mergeable", "changed_files")
    }
    identity.update({
        kind: {
            "ref": pr[kind]["ref"], "sha": pr[kind]["sha"],
            "repo": {"full_name": repository},
        }
        for kind in ("base", "head")
    })
    context: dict[str, Any] = {
        "version": 1, "repository": repository, "pr": identity, "boundary": boundary,
        "mechanical": False, "documents": {}, "reason": "", "patches": [],
    }

    for item in files:
        path = item.get("filename")

        if not isinstance(path, str) or not isinstance(item.get("status"), str):
            fail("Invalid changed-file metadata")

        # Do not pass configuration, credentials or workflow instructions to AI.
        patch = item.get("patch", "") if path.startswith(("doc/", "src/")) else ""

        if not isinstance(patch, str) or len(patch.encode("utf-8")) > MAX_BYTES:
            fail("Patch evidence is invalid or oversized")

        context["patches"].append({"path": path, "status": item["status"], "patch": patch})

    commits = comparison.get("commits")
    single = (
        comparison.get("ahead_by") == 1
        and isinstance(commits, list)
        and len(commits) == 1
        and isinstance(commits[0], dict)
        and commits[0].get("sha") == head
        and isinstance(commits[0].get("parents"), list)
        and len(commits[0]["parents"]) == 1
        and isinstance(commits[0]["parents"][0], dict)
        and commits[0]["parents"][0].get("sha") == boundary
    )

    if not single:
        context["reason"] = "History is not a provable single linear commit."
        return context

    if not files or len(files) > 5 or any(
        not DOCUMENT.fullmatch(item["filename"]) or item["status"] != "modified"
        for item in files
    ):
        context["reason"] = "Only up to five modified regular doc/*.md files are certified."
        return context

    paths = [item["filename"] for item in files]

    try:
        versions = [
            read_documents(repository, commit, paths)
            for commit in (boundary, base, head)
        ]
    except REBASE.RebaseNeedsAttention as error:
        context["reason"] = str(error)
        return context

    for path in paths:
        original, current, incoming = [version[path] for version in versions]
        resolution = POLICY.merge_document(original, current, incoming)
        context["documents"][path] = {
            "base": original, "ours": current, "theirs": incoming,
            "resolution": resolution,
        }

    context["mechanical"] = all(
        document["resolution"] is not None for document in context["documents"].values()
    )
    context["reason"] = (
        "Both document versions can be preserved mechanically."
        if context["mechanical"]
        else "Document changes cannot be certified without choosing content."
    )
    return context


def assert_current(context: dict[str, Any]) -> None:
    repository, original = context["repository"], context["pr"]
    current = REBASE.api(f"repos/{repository}/pulls/{original['number']}")
    validate_pr(current, repository)

    if (
        current["draft"] != original["draft"]
        or current["base"]["ref"] != original["base"]["ref"]
        or any(current["head"][field] != original["head"][field] for field in ("ref", "sha"))
        or REBASE.observed(Path.cwd(), original["base"]["ref"]) != original["base"]["sha"]
    ):
        fail("PR base, head or readiness changed after discovery")


def read_request(payload: Any) -> dict[str, str]:
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        fail("Invalid agent output")

    items = payload["items"]

    if len(items) != 1 or not isinstance(items[0], dict):
        fail("Exactly one resolution output is required")

    item = items[0]

    if (
        set(item) - {"type", "decision", "explanation", "output_id"}
        or item.get("type") != "resolve_conflict"
        or item.get("decision") not in ("apply-mechanical", "needs-decision", "proposal-only")
        or not isinstance(item.get("explanation"), str)
        or not 1 <= len(item["explanation"]) <= 6000
    ):
        fail("Invalid resolution action; the agent cannot choose a target")

    return item


def temporary() -> Path:
    return Path(os.environ["RUNNER_TEMP"]) / "ai-conflict"


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=True) + "\n")


def read_json(path: Path) -> Any:
    if path.stat().st_size > 2 * 1024 * 1024:
        fail("Context exceeds its size limit")

    return json.loads(path.read_text())


def output(name: str, value: str) -> None:
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as stream:
        stream.write(f"{name}={value}\n")


def report(context: dict[str, Any] | None, message: str) -> None:
    prefix = ""

    if context:
        number, repository = context["pr"]["number"], context["repository"]
        prefix = f"[PR #{number}](https://github.com/{repository}/pull/{number}): "

    print(prefix + message)

    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as stream:
        stream.write(prefix + message + "\n\n")


def rebase_candidate(context: dict[str, Any]) -> str:
    pr, repository = context["pr"], context["repository"]
    base, head, boundary = pr["base"]["sha"], pr["head"]["sha"], context["boundary"]
    source = Path.cwd()

    if REBASE.git(source, "rev-parse", "HEAD").stdout.strip() != context["source_sha"]:
        fail("Trusted default-branch checkout changed after preparation")

    if REBASE.protected(repository, pr["head"]["ref"]):
        raise REBASE.RebaseNeedsAttention("Head branch is protected")

    repo = temporary() / "rebase"
    repo.mkdir(parents=True)
    REBASE.git(repo, "init", "--quiet")
    REBASE.git(repo, "config", "user.name", "github-actions[bot]")
    REBASE.git(repo, "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    REBASE.git(repo, "remote", "add", "origin", f"https://github.com/{repository}.git")

    for kind in ("base", "head"):
        if REBASE.git(repo, "check-ref-format", f"refs/heads/{pr[kind]['ref']}", check=False).returncode:
            fail("Invalid branch ref")

    REBASE.git(repo, "fetch", "--quiet", "--no-tags", "origin", base, head)

    if REBASE.single_commit_boundary(repo, base, head) != boundary:
        fail("The single-commit boundary could not be independently verified")

    headers = REBASE.git(repo, "cat-file", "commit", head).stdout.split("\n\n", 1)[0]

    if any(line.startswith(("gpgsig ", "gpgsig-sha256 ")) for line in headers.splitlines()):
        raise REBASE.RebaseNeedsAttention("Signed commits are not rewritten")

    changed = REBASE.git(repo, "diff", "--name-status", "--no-renames", boundary, head).stdout.splitlines()
    expected = {f"M\t{path}" for path in context["documents"]}

    if set(changed) != expected:
        fail("Commit changes differ from certified documentation")

    REBASE.git(repo, "checkout", "--quiet", "--detach", head)
    result = REBASE.git(
        repo, "rebase", "--reapply-cherry-picks", "--empty=stop",
        "--onto", base, boundary, head, check=False,
    )

    if result.returncode:
        try:
            conflicts = REBASE.git(
                repo, "diff", "--name-only", "-z", "--diff-filter=U",
            ).stdout.rstrip("\0").split("\0")

            if not conflicts or any(path not in context["documents"] for path in conflicts):
                raise REBASE.RebaseNeedsAttention("Rebase has an uncertified conflict")

            for path in conflicts:
                document = context["documents"][path]
                entries = REBASE.git(repo, "ls-files", "--stage", "--", path).stdout.splitlines()

                if len(entries) != 3 or any(not entry.startswith("100644 ") for entry in entries):
                    raise REBASE.RebaseNeedsAttention("Conflict is not three regular document versions")

                for stage, version in enumerate(("base", "ours", "theirs"), start=1):
                    if REBASE.git(repo, "show", f":{stage}:{path}").stdout != document[version]:
                        fail("Conflict index differs from immutable source evidence")

                (repo / path).write_text(document["resolution"])

            REBASE.git(repo, "--literal-pathspecs", "add", "--", *conflicts)
            continued = REBASE.git(repo, "rebase", "--continue", check=False)

            if continued.returncode:
                raise REBASE.RebaseNeedsAttention("The certified resolution did not complete the rebase")
        except (REBASE.RebaseError, subprocess.CalledProcessError):
            abort = REBASE.git(repo, "rebase", "--abort", check=False)

            if abort.returncode:
                fail("Could not abort the isolated rebase")

            raise

    new_head = REBASE.git(repo, "rev-parse", "HEAD").stdout.strip()

    if REBASE.git(repo, "rev-list", "--count", f"{base}..{new_head}").stdout.strip() != "1":
        fail("Rebase changed the number of PR commits")

    for path, document in context["documents"].items():
        if REBASE.git(repo, "show", f"{new_head}:{path}").stdout != document["resolution"]:
            fail("Rebased document differs from its certified resolution")

    for path, document in context["documents"].items():
        (source / path).write_text(document["resolution"])

    return new_head


def discover(repository: str) -> None:
    pr = choose_pr(
        repository, os.environ["DEFAULT_BRANCH"],
        manual=os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch",
        number=os.environ.get("PR_NUMBER", ""),
    )
    numbers = [pr["number"]] if pr else []

    output("matrix", json.dumps({"include": [{"number": number} for number in numbers]}))
    output("selected", "true" if numbers else "false")
    report(
        {"repository": repository, "pr": pr} if pr else None,
        "Selected one default-branch conflict; stacked children are not updated."
        if pr else "No eligible default-branch conflict.",
    )


def prepare(repository: str) -> None:
    number = os.environ.get("PR_NUMBER", "")

    if not re.fullmatch(r"[1-9][0-9]*", number):
        fail("The reusable workflow requires one positive PR number")

    pr = refresh_mergeability(repository, int(number), REBASE.api(f"repos/{repository}/pulls/{number}"))

    if pr.get("mergeable") is None:
        fail("GitHub mergeability is still unknown after bounded retries")

    if type(pr["mergeable"]) is not bool:
        fail("Invalid mergeability metadata")

    if (
        pr["base"]["ref"] != os.environ["DEFAULT_BRANCH"]
        or pr["mergeable"]
        or (pr["draft"] and os.environ.get("MANUAL_RUN") != "true")
    ):
        output("selected", "false")
        report({"repository": repository, "pr": pr},
               "No eligible conflict; no inference or branch update requested.")
        return

    if not os.environ.get("COPILOT_GITHUB_TOKEN"):
        fail("Configure COPILOT_GITHUB_TOKEN with Copilot Requests permission; no inference was started")

    context = build_context(repository, pin_live_base(pr))
    context["source_sha"] = REBASE.git(Path.cwd(), "rev-parse", "HEAD").stdout.strip()
    write_json(temporary() / "context.json", context)
    output("selected", "true")
    report(context, context["reason"])


def verify(repository: str) -> None:
    context = read_json(temporary() / "context.json")

    if not isinstance(context, dict) or context.get("version") != 1 or context.get("repository") != repository:
        fail("Invalid authoritative context")

    validate_pr(context.get("pr"), repository)
    assert_current(context)
    fresh = build_context(repository, context["pr"])
    fresh["source_sha"] = context["source_sha"]
    context = fresh
    request = read_request(read_json(Path(os.environ["GH_AW_AGENT_OUTPUT"])))
    state = {"context": context, "request": request, "publish": False, "new_head": None}

    if request["decision"] == "apply-mechanical":
        if not context["mechanical"]:
            fail("Agent requested an update without a certified mechanical resolution")

        try:
            state["new_head"] = rebase_candidate(context)
            state["publish"] = True
        except REBASE.RebaseNeedsAttention as error:
            state["blocker"] = str(error)
            report(context, f"Automatic update blocked: {error}")

    write_json(temporary() / "verified.json", state)
    output("publish", "true" if state["publish"] else "false")


def publish(repository: str) -> None:
    state = read_json(temporary() / "verified.json")

    if not isinstance(state, dict) or not isinstance(state.get("context"), dict):
        fail("Missing verified resolution state")

    context, request = state["context"], read_request({"items": [state["request"]]})

    if context.get("repository") != repository or type(state.get("publish")) is not bool:
        fail("Invalid verified resolution state")

    validate_pr(context.get("pr"), repository)
    assert_current(context)
    pr = context["pr"]
    outcome = "Needs a logic decision" if request["decision"] == "needs-decision" else "Proposal only"

    if state["publish"]:
        if os.environ.get("DOCUMENTATION_RESULT") != "success":
            fail("Documentation validation has not succeeded")

        token = os.environ.get("REBASE_TOKEN")
        new_head = state.get("new_head")

        if not token or not isinstance(new_head, str) or not REBASE.SHA.fullmatch(new_head):
            fail("Missing branch credential or verified commit")

        repo = temporary() / "rebase"
        base, head = pr["base"]["sha"], pr["head"]["sha"]

        if (
            REBASE.git(repo, "rev-parse", "HEAD").stdout.strip() != new_head
            or REBASE.observed(repo, pr["base"]["ref"]) != base
            or REBASE.protected(repository, pr["head"]["ref"])
        ):
            fail("Base, candidate or branch protection changed before publication")

        paths = REBASE.git(repo, "diff", "--name-only", "--no-renames", base, new_head).stdout.splitlines()

        if (
            any(path not in context["documents"] for path in paths)
            or REBASE.git(repo, "rev-list", "--count", f"{base}..{new_head}").stdout.strip() != "1"
            or REBASE.git(repo, "rev-parse", f"{new_head}^").stdout.strip() != base
        ):
            fail("Candidate history or changed paths are no longer certified")

        for path, document in context["documents"].items():
            resolution = POLICY.merge_document(document["base"], document["ours"], document["theirs"])

            if resolution is None or REBASE.git(repo, "show", f"{new_head}:{path}").stdout != resolution:
                fail("Candidate document is no longer mechanically certified")

        assert_current(context)

        owners = [
            item["number"] for item in open_prs(repository)
            if same_repository(item, repository) and item["head"]["ref"] == pr["head"]["ref"]
        ]

        if owners != [pr["number"]]:
            fail("PR head ownership changed or is ambiguous")

        if REBASE.observed(repo, pr["base"]["ref"]) != base:
            fail("Base moved immediately before publication")

        ref = f"refs/heads/{pr['head']['ref']}"
        setattr(REBASE, "GIT_AUTH", base64.b64encode(f"x-access-token:{token}".encode()).decode())

        try:
            pushed = REBASE.git(
                repo, "push", f"--force-with-lease={ref}:{head}",
                "origin", f"{new_head}:{ref}", check=False,
            )
        finally:
            setattr(REBASE, "GIT_AUTH", None)

        if pushed.returncode:
            fail("Push failed or the PR head changed; no retry or weaker lease was used")

        if REBASE.observed(repo, pr["base"]["ref"]) != base:
            fail("Branch was updated, but its base moved during publication; rerun reconciliation")

        outcome = "Applied a mechanically certified documentation resolution"

    run_id = os.environ["GITHUB_RUN_ID"]

    if not run_id.isdecimal():
        fail("Invalid workflow run identity")

    explanation = request["explanation"].replace("@", "@\u200b").replace("<", "&lt;")
    quoted = "\n".join("> " + line for line in explanation.splitlines())
    body = (
        marker(pr) + f"\n\n**AI conflict resolution: {outcome}.**\n\n"
        f"Base: `{pr['base']['sha']}`. Original head: `{pr['head']['sha']}`.\n\n"
        + (f"Updated head: `{state['new_head']}`. Documentation checks passed.\n\n" if state["publish"] else
           "No branch update was made. This proposal is not a tested resolution.\n\n")
        + quoted + "\n\n"
        + (f"Automatic update blocked: {state['blocker']}.\n\n" if state.get("blocker") else "")
        + f"Generated by [Analyze a pull request conflict](https://github.com/{repository}/actions/runs/{run_id})."
    )
    response = subprocess.run(
        ["gh", "api", "--method", "POST", f"repos/{repository}/issues/{pr['number']}/comments", "--input", "-"],
        input=json.dumps({"body": body}), text=True, capture_output=True, timeout=120, check=False,
    )

    if response.returncode:
        fail(f"{outcome}; PR comment publication failed")

    comment = json.loads(response.stdout)

    if (
        not isinstance(comment, dict)
        or type(comment.get("id")) is not int
        or comment["id"] <= 0
        or comment.get("body") != body
    ):
        fail(f"{outcome}; comment confirmation is invalid")

    report(context, outcome + ". No PR was merged.")


def main() -> int:
    try:
        repository = os.environ["GITHUB_REPOSITORY"]

        if not REBASE.REPOSITORY.fullmatch(repository) or len(sys.argv) != 2:
            fail("Invalid repository or phase")

        phases = {"discover": discover, "prepare": prepare, "verify": verify, "publish": publish}

        if sys.argv[1] not in phases:
            fail("Expected discover, prepare, verify or publish")

        phases[sys.argv[1]](repository)
        return 0
    except (
        REBASE.RebaseError, subprocess.SubprocessError, OSError,
        ValueError, KeyError, TypeError,
    ) as error:
        print(f"Conflict automation failed: {error}", file=sys.stderr)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")

        if summary:
            with Path(summary).open("a") as stream:
                stream.write("**Conflict automation failed.** No successful resolution is implied.\n")

        return 1


if __name__ == "__main__":
    sys.exit(main())
