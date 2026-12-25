#!/usr/bin/env python3
"""Reconcile PR branches only from independently recorded base boundaries."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#
# Environment:
#   GitHub Actions supplies GH_TOKEN, REBASE_TOKEN, GITHUB_REPOSITORY,
#   DEFAULT_BRANCH, GITHUB_RUN_ID, RUNNER_TEMP and GITHUB_STEP_SUMMARY.
#
# Details:
#   Runs on the GitHub runner from the trusted default-branch checkout. Reads
#   previous snapshots from trusted artifacts, verified workflow-run metadata, or
#   a provable single-commit boundary, and records new snapshots in RUNNER_TEMP
#   for upload. Rebases only verified same-repository histories.
#   It reports unsafe chains as needing manual attention and exits nonzero for
#   operational failures. PR outcomes appear in logs and the linked job summary.
#
# Effects:
#   May rewrite eligible remote PR branches using exact-SHA force-with-lease.
#   Temporary Git worktrees are isolated and hooks are disabled.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/auto-rebase.yml`.
#

from collections.abc import Callable
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any
from urllib.parse import quote
import zipfile


GIT_AUTH: str | None = None
SHA = re.compile(r"[0-9a-f]{40}\Z")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")


class RebaseError(RuntimeError):
    """A branch cannot be safely rebased."""


class RebaseNeedsAttention(RebaseError):
    """A PR is intentionally blocked without an operational workflow failure."""


class RebaseAbortError(RebaseError):
    """A failed rebase could not be cleaned up."""


class HistoricalHeadBoundaryError(RebaseNeedsAttention):
    """Historical base is current but was not yet included in the PR head."""


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run Git without hooks or user-provided merge drivers."""
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_EDITOR": "true",
        "GIT_SEQUENCE_EDITOR": "true",
    }

    if GIT_AUTH:
        environment.update({
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {GIT_AUTH}",
        })

    return subprocess.run(
        [
            "git", "-C", str(repo),
            "-c", "core.hooksPath=/dev/null",
            "-c", "commit.gpgsign=false",
            "-c", "rebase.updateRefs=false",
            "-c", "rebase.autostash=false",
            *args,
        ],
        text=True,
        capture_output=True,
        check=check,
        env=environment,
    )


def rebase_branch(repo: Path, old_base: str, new_base: str, head: str) -> str:
    """Replay a linear branch, stopping on conflicts and preserving commits."""
    merges = git(repo, "rev-list", "--merges", f"{old_base}..{head}").stdout.strip()

    if merges:
        raise RebaseNeedsAttention("PR history contains merge commits")

    commits = git(repo, "rev-list", "--reverse", f"{old_base}..{head}").stdout.splitlines()

    if not commits:
        raise RebaseNeedsAttention("PR contains no commits to replay")

    for commit in commits:
        headers = git(repo, "cat-file", "commit", commit).stdout.split("\n\n", 1)[0]

        if any(line.startswith(("gpgsig ", "gpgsig-sha256 ")) for line in headers.splitlines()):
            raise RebaseNeedsAttention("PR history contains signed commits")

    checkout = git(repo, "checkout", "--quiet", "--detach", head, check=False)

    if checkout.returncode:
        raise RebaseError("Could not check out PR head for rebase")

    result = git(
        repo, "rebase", "--reapply-cherry-picks", "--empty=stop",
        "--onto", new_base, old_base, head, check=False,
    )

    if result.returncode:
        conflicts = git(repo, "diff", "--name-only", "--diff-filter=U").stdout.strip()
        aborted = git(repo, "rebase", "--abort", check=False)

        if aborted.returncode and (
            (repo / ".git/rebase-merge").exists() or (repo / ".git/rebase-apply").exists()
        ):
            raise RebaseAbortError("Failed rebase could not be aborted")

        if conflicts:
            raise RebaseNeedsAttention("Rebase requires manual conflict resolution")

        raise RebaseError("Git rebase failed without a content conflict")

    new_head = git(repo, "rev-parse", "HEAD").stdout.strip()
    replayed = git(repo, "rev-list", "--count", f"{new_base}..{new_head}").stdout.strip()

    if replayed != str(len(commits)):
        raise RebaseError("Rebase changed the number of PR commits")

    return new_head


def saved_boundary(
    pr: dict[str, Any],
    snapshot: dict[str, Any],
    head: str,
    is_ancestor: Callable[[str, str], bool],
    new_base: str | None = None,
) -> str | None:
    """Return a previously observed boundary only if branch history is intact."""
    if snapshot.get("head_ref") != pr["head_ref"]:
        return None

    old_base = snapshot.get("base_sha")
    old_head = snapshot.get("head_sha")

    if not isinstance(old_base, str) or not isinstance(old_head, str):
        return None

    if not is_ancestor(old_base, old_head) or not is_ancestor(old_head, head):
        return None

    if snapshot.get("base_ref") != pr["base_ref"] and (
        new_base is None or not is_ancestor(old_base, new_base)
    ):
        return None

    return old_base


def order_prs(prs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[int]]:
    """Order a PR graph parent first; block cycles and ambiguous branch owners."""
    by_head: dict[str, list[dict[str, Any]]] = {}

    for pr in prs:
        by_head.setdefault(pr["head_ref"], []).append(pr)

    ordered: list[dict[str, Any]] = []
    blocked: set[int] = set()
    visiting: set[int] = set()
    completed: set[int] = set()

    def visit(pr: dict[str, Any]) -> bool:
        number = pr["number"]

        if number in completed:
            return number not in blocked

        if number in visiting:
            blocked.add(number)
            return False

        visiting.add(number)
        owners = by_head.get(pr["head_ref"], [])
        parents = by_head.get(pr["base_ref"], [])
        valid = len(owners) == 1 and len(parents) <= 1

        if valid and parents:
            valid = visit(parents[0])

        visiting.remove(number)
        completed.add(number)

        if valid:
            ordered.append(pr)
        else:
            blocked.add(number)

        return valid

    for pr in prs:
        visit(pr)

    return ordered, blocked


def api(path: str, *, paginate: bool = False, binary: bool = False) -> Any:
    """Read GitHub metadata without exposing credentials in command arguments."""
    command = ["gh", "api"]

    if paginate:
        command.extend(["--paginate", "--slurp"])

    command.append(path)
    result = subprocess.run(command, capture_output=True, check=False, timeout=120)

    if result.returncode:
        raise RebaseError(f"GitHub API request failed: {path} (exit {result.returncode})")

    if binary:
        return result.stdout

    try:
        return json.loads(result.stdout)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RebaseError(f"GitHub API returned invalid JSON: {path}") from error


def load_state(repository: str, default_branch: str, run_id: int) -> dict[str, Any]:
    """Load the newest available state from a trusted completed workflow run."""
    pages = api(
        f"repos/{repository}/actions/workflows/auto-rebase.yml/runs"
        "?status=completed&per_page=100",
        paginate=True,
    )
    runs = [run for page in pages for run in page["workflow_runs"]]
    runs.sort(key=lambda run: run["updated_at"], reverse=True)
    manual_default_sha = None

    for run in runs:
        if (
            run["id"] == run_id
            or run["head_branch"] != default_branch
            or run["event"] not in ("workflow_run", "schedule", "repository_dispatch", "workflow_dispatch")
            or run["head_repository"]["full_name"] != repository
        ):
            continue

        if run["event"] == "workflow_dispatch":
            head = run.get("head_sha")

            if not isinstance(head, str) or not SHA.fullmatch(head):
                raise RebaseError("Manual snapshot run has an invalid commit ID")

            if manual_default_sha is None:
                branch = api(f"repos/{repository}/branches/{quote(default_branch, safe='')}")

                if (
                    not isinstance(branch, dict)
                    or not isinstance(branch.get("commit"), dict)
                    or not isinstance(branch["commit"].get("sha"), str)
                    or not SHA.fullmatch(branch["commit"]["sha"])
                ):
                    raise RebaseError("Default branch commit is unavailable")

                manual_default_sha = branch["commit"]["sha"]

            comparison = api(f"repos/{repository}/compare/{head}...{manual_default_sha}")

            if (
                not isinstance(comparison, dict)
                or comparison.get("status") not in ("ahead", "identical", "behind", "diverged")
                or not isinstance(comparison.get("base_commit"), dict)
                or comparison["base_commit"].get("sha") != head
                or not isinstance(comparison.get("merge_base_commit"), dict)
                or not isinstance(comparison["merge_base_commit"].get("sha"), str)
                or not SHA.fullmatch(comparison["merge_base_commit"]["sha"])
            ):
                raise RebaseError("Manual snapshot ancestry is unavailable")

            if comparison["status"] not in ("ahead", "identical") or comparison["merge_base_commit"]["sha"] != head:
                continue

        artifacts = api(
            f"repos/{repository}/actions/runs/{run['id']}/artifacts?per_page=100",
            paginate=True,
        )
        expected = f"auto-rebase-state-{run['id']}-{run['run_attempt']}"
        matches = [
            item for page in artifacts for item in page["artifacts"]
            if item["name"] == expected and not item["expired"]
        ]

        if not matches:
            continue

        if len(matches) != 1:
            raise RebaseError("Multiple snapshots exist for one workflow attempt")

        if matches[0]["size_in_bytes"] > 1024 * 1024:
            raise RebaseError("Snapshot archive exceeds the size limit")

        data = api(f"repos/{repository}/actions/artifacts/{matches[0]['id']}/zip", binary=True)

        if len(data) > 1024 * 1024:
            raise RebaseError("Snapshot archive exceeds the size limit")

        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()

                if len(entries) != 1 or entries[0].filename != "state.json" or entries[0].file_size > 1024 * 1024:
                    raise RebaseError("Snapshot archive has an unexpected shape")

                state = json.loads(archive.read(entries[0]))
        except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RebaseError("Snapshot archive is invalid") from error

        if not isinstance(state, dict) or state.get("version") != 1 or not isinstance(state.get("prs"), dict):
            raise RebaseError("Snapshot contents are invalid")

        for number, item in state["prs"].items():
            if (
                not isinstance(number, str)
                or not number.isdecimal()
                or not isinstance(item, dict)
                or not isinstance(item.get("base_ref"), str)
                or not isinstance(item.get("head_ref"), str)
                or not isinstance(item.get("base_sha"), str)
                or not isinstance(item.get("head_sha"), str)
                or not SHA.fullmatch(item["base_sha"])
                or not SHA.fullmatch(item["head_sha"])
            ):
                raise RebaseError("Snapshot entry is invalid")

        return state["prs"]

    return {}


def normalize_prs(repository: str, pages: list[Any]) -> list[dict[str, Any]]:
    """Extract same-repository PR metadata without trusting labels or titles."""
    prs = []

    for page in pages:
        for item in page:
            head = item["head"]
            base = item["base"]

            if head["repo"] is None or head["repo"]["full_name"] != repository:
                continue

            if base["repo"] is None or base["repo"]["full_name"] != repository:
                continue

            if not SHA.fullmatch(head["sha"]) or not SHA.fullmatch(base["sha"]):
                raise RebaseError(f"PR #{item['number']} contains an invalid commit ID")

            prs.append({
                "number": item["number"],
                "head_ref": head["ref"],
                "head_sha": head["sha"],
                "base_ref": base["ref"],
                "base_sha": base["sha"],
            })

    return prs


def refresh_refs(repo: Path, prs: list[dict[str, Any]]) -> None:
    """Use fetched branch tips, not potentially stale PR base metadata."""
    for pr in prs:
        for kind in ("base", "head"):
            branch = pr[f"{kind}_ref"]
            ref = f"refs/heads/{branch}"

            if git(repo, "check-ref-format", ref, check=False).returncode:
                raise RebaseError(f"PR #{pr['number']} has an invalid {kind} ref")

            result = git(repo, "rev-parse", "--verify", f"refs/remotes/origin/{branch}", check=False)
            sha = result.stdout.strip()

            if result.returncode or not SHA.fullmatch(sha):
                raise RebaseError(f"PR #{pr['number']} has an unavailable {kind} ref")

            if kind == "head" and pr["head_sha"] != sha:
                raise RebaseError(f"PR #{pr['number']} head changed during discovery")

            pr[f"{kind}_sha"] = sha


def protected(repository: str, branch: str) -> bool:
    """Refuse protected branch heads, including active repository rulesets."""
    encoded = quote(branch, safe="")
    info = api(f"repos/{repository}/branches/{encoded}")

    if not isinstance(info, dict) or not isinstance(info.get("protected"), bool):
        raise RebaseError("malformed branch protection metadata")

    if info["protected"]:
        return True

    pages = api(f"repos/{repository}/rules/branches/{encoded}?per_page=100", paginate=True)

    return any(page for page in pages)


def assert_live_pr(repository: str, pr: dict[str, Any], head: str) -> None:
    """Recheck PR identity before publishing a rewritten branch."""
    current = api(f"repos/{repository}/pulls/{pr['number']}")
    head_repo = current["head"]["repo"]
    base_repo = current["base"]["repo"]

    if (
        current["state"] != "open"
        or head_repo is None
        or head_repo["full_name"] != repository
        or base_repo is None
        or base_repo["full_name"] != repository
        or current["head"]["ref"] != pr["head_ref"]
        or current["head"]["sha"] != head
        or current["base"]["ref"] != pr["base_ref"]
    ):
        raise RebaseError("pull request or its branch changed during rebase")


def observed(repo: Path, branch: str) -> str:
    """Read the exact branch tip directly from the remote."""
    ref = f"refs/heads/{branch}"
    query = git(repo, "ls-remote", "--refs", "origin", ref, check=False)
    result = query.stdout.splitlines()

    if query.returncode or len(result) != 1:
        raise RebaseError(f"Unable to read branch {branch}")

    sha, separator, name = result[0].partition("\t")

    if not separator or name != ref or not SHA.fullmatch(sha):
        raise RebaseError(f"Invalid remote branch response for {branch}")

    return sha


def is_ancestor(repo: Path, parent: str, child: str) -> bool:
    result = git(repo, "merge-base", "--is-ancestor", parent, child, check=False)

    if result.returncode not in (0, 1):
        raise RebaseError("Could not verify Git ancestry")

    return result.returncode == 0


def workflow_boundary(repo: Path, repository: str, pr: dict[str, Any], base: str, head: str) -> str | None:
    """Recover an unambiguous boundary from GitHub's PR workflow-run metadata."""
    repository_info = api(f"repos/{repository}")

    if not isinstance(repository_info, dict) or type(repository_info.get("id")) is not int:
        raise RebaseError("repository identity is unavailable")

    repository_id = repository_info["id"]
    pages = api(
        f"repos/{repository}/actions/runs?event=pull_request&head_sha={head}&per_page=100",
        paginate=True,
    )

    if not isinstance(pages, list) or not pages:
        raise RebaseError("historical workflow records are incomplete")

    total = None
    runs = []

    for page in pages:
        if (
            not isinstance(page, dict)
            or type(page.get("total_count")) is not int
            or not isinstance(page.get("workflow_runs"), list)
        ):
            raise RebaseError("historical workflow records are incomplete")

        count = page["total_count"]

        if count < 0 or count >= 1000 or (total is not None and count != total):
            raise RebaseError("historical workflow records are incomplete")

        total = count
        runs.extend(page["workflow_runs"])

    if total != len(runs):
        raise RebaseError("historical workflow records are incomplete")

    candidates: set[str] = set()
    run_ids: set[int] = set()

    for run in runs:
        if (
            not isinstance(run, dict)
            or type(run.get("id")) is not int
            or run["id"] <= 0
            or run["id"] in run_ids
            or not isinstance(run.get("pull_requests"), list)
            or not run["pull_requests"]
        ):
            raise RebaseError("historical workflow records are incomplete")

        run_ids.add(run["id"])

        for item in run["pull_requests"]:
            if not isinstance(item, dict) or type(item.get("number")) is not int:
                raise RebaseError("historical workflow records are incomplete")

            if item["number"] != pr["number"]:
                continue

            historical_head = item.get("head")
            historical_base = item.get("base")
            run_repository = run.get("repository")
            head_repository = run.get("head_repository")

            if (
                run.get("event") != "pull_request"
                or run.get("head_branch") != pr["head_ref"]
                or run.get("head_sha") != head
                or not isinstance(run_repository, dict)
                or run_repository.get("id") != repository_id
                or not isinstance(head_repository, dict)
                or head_repository.get("id") != repository_id
                or not isinstance(historical_head, dict)
                or historical_head.get("ref") != pr["head_ref"]
                or historical_head.get("sha") != head
                or not isinstance(historical_head.get("repo"), dict)
                or historical_head["repo"].get("id") != repository_id
                or not isinstance(historical_base, dict)
                or historical_base.get("ref") != pr["base_ref"]
                or not isinstance(historical_base.get("repo"), dict)
                or historical_base["repo"].get("id") != repository_id
                or not isinstance(historical_base.get("sha"), str)
                or not SHA.fullmatch(historical_base["sha"])
            ):
                raise RebaseError("historical workflow record does not match the pull request")

            candidates.add(historical_base["sha"])

    if not candidates:
        return None

    if len(candidates) != 1:
        raise RebaseError("historical workflow records disagree on the base")

    boundary = candidates.pop()

    if not is_ancestor(repo, boundary, base):
        raise RebaseNeedsAttention("historical workflow base ancestry cannot be verified")

    if not is_ancestor(repo, boundary, head):
        raise HistoricalHeadBoundaryError("historical workflow base ancestry cannot be verified")

    return boundary


def single_commit_boundary(repo: Path, base: str, head: str) -> str | None:
    """Identify a single linear commit whose parent is already in the base."""
    count = git(repo, "rev-list", "--count", f"{base}..{head}").stdout.strip()

    if count != "1":
        return None

    parents = git(repo, "rev-list", "--parents", "--max-count=1", head).stdout.split()

    if len(parents) != 2 or parents[0] != head or not SHA.fullmatch(parents[1]):
        return None

    return parents[1] if is_ancestor(repo, parents[1], base) else None


def store_state(path: Path, state: dict[str, Any]) -> None:
    """Atomically replace the local snapshot after each completed update."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": 1, "prs": state}, sort_keys=True) + "\n")
    temporary.replace(path)


def snapshot(pr: dict[str, Any], base: str, head: str) -> dict[str, str]:
    return {
        "base_ref": pr["base_ref"],
        "base_sha": base,
        "head_ref": pr["head_ref"],
        "head_sha": head,
    }


def reconcile(
    repo: Path,
    repository: str,
    prs: list[dict[str, Any]],
    state: dict[str, Any],
    state_path: Path,
    report: Callable[[str], None] | None = None,
) -> tuple[list[str], bool]:
    """Update safe chains in order and retain usable boundaries for later runs."""
    ordered, blocked = order_prs(prs)
    refs: dict[str, str] = {}
    stopped: set[int] = set(blocked)
    errors: set[int] = set()
    messages: list[str] = []

    def record(message: str) -> None:
        messages.append(message)

        if report is not None:
            report(message)

    for number in sorted(blocked):
        record(f"PR #{number}: needs manual attention: stack is cyclic or ambiguous")
    open_numbers = {str(pr["number"]) for pr in prs}
    state = {number: value for number, value in state.items() if number in open_numbers}

    for pr in prs:
        for kind in ("base", "head"):
            branch = pr[f"{kind}_ref"]
            sha = pr[f"{kind}_sha"]
            previous = refs.setdefault(branch, sha)

            if previous != sha:
                raise RebaseError(f"Inconsistent observed tip for branch {branch}")

        if is_ancestor(repo, pr["base_sha"], pr["head_sha"]):
            state[str(pr["number"])] = snapshot(pr, pr["base_sha"], pr["head_sha"])

    store_state(state_path, state)
    by_head = {pr["head_ref"]: pr for pr in prs}

    for pr in ordered:
        number = pr["number"]
        parent = by_head.get(pr["base_ref"])

        if parent and parent["number"] in stopped:
            stopped.add(number)
            record(f"PR #{number}: needs manual attention: its parent was not updated (PR #{parent['number']})")
            continue

        base = refs[pr["base_ref"]]
        head = refs[pr["head_ref"]]

        try:
            if observed(repo, pr["head_ref"]) != head or observed(repo, pr["base_ref"]) != base:
                raise RebaseError("branch changed since discovery")

            if is_ancestor(repo, base, head):
                state[str(number)] = snapshot(pr, base, head)
                store_state(state_path, state)
                record(f"PR #{number}: already up to date")
                continue

            previous = state.get(str(number))

            if not isinstance(previous, dict):
                try:
                    boundary = workflow_boundary(repo, repository, pr, base, head)
                except HistoricalHeadBoundaryError:
                    boundary = single_commit_boundary(repo, base, head)

                    if boundary is None:
                        raise

                if boundary is None:
                    boundary = single_commit_boundary(repo, base, head)

                if boundary is None:
                    raise RebaseNeedsAttention("no trusted previous base snapshot is available")
            else:
                boundary = saved_boundary(pr, previous, head, lambda a, b: is_ancestor(repo, a, b), base)

            if boundary is None:
                raise RebaseNeedsAttention("previous base boundary cannot be verified")

            if protected(repository, pr["head_ref"]):
                raise RebaseNeedsAttention("head branch is protected")

            new_head = rebase_branch(repo, boundary, base, head)

            if observed(repo, pr["base_ref"]) != base:
                raise RebaseError("base branch changed during rebase")

            if protected(repository, pr["head_ref"]):
                raise RebaseNeedsAttention("head branch became protected during rebase")

            assert_live_pr(repository, pr, head)

            if observed(repo, pr["base_ref"]) != base:
                raise RebaseError("base branch changed before publication")

            ref = f"refs/heads/{pr['head_ref']}"
            result = git(
                repo, "push", f"--force-with-lease={ref}:{head}",
                "origin", f"{new_head}:{ref}", check=False,
            )

            if result.returncode:
                raise RebaseError("push failed or the head branch changed")

            refs[pr["head_ref"]] = new_head
            state[str(number)] = snapshot(pr, base, new_head)
            store_state(state_path, state)

            try:
                current_base = observed(repo, pr["base_ref"])
            except RebaseError as error:
                stopped.add(number)
                errors.add(number)
                record(f"PR #{number}: rebased, but base verification failed: {error}")
                continue

            if current_base != base:
                stopped.add(number)
                errors.add(number)
                record(f"PR #{number}: rebased, but base branch changed during publication")
                continue

            record(f"PR #{number}: rebased")
        except RebaseAbortError:
            raise
        except RebaseNeedsAttention as error:
            stopped.add(number)
            record(f"PR #{number}: needs manual attention: {error}")
        except RebaseError as error:
            stopped.add(number)
            errors.add(number)
            record(f"PR #{number}: failed: {error}")

    return messages, bool(errors)


def main() -> int:
    global GIT_AUTH

    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["REBASE_TOKEN"]
    default_branch = os.environ["DEFAULT_BRANCH"]
    state_path = Path(os.environ["RUNNER_TEMP"]) / "auto-rebase/state.json"
    summary = Path(os.environ["GITHUB_STEP_SUMMARY"])

    def report(message: str) -> None:
        print(message, flush=True)
        escaped = re.sub(r"([\\`*_\[\]<>])", r"\\\1", message)
        linked = re.sub(
            r"PR #(\d+)",
            lambda match: f"[PR #{match[1]}](https://github.com/{repository}/pull/{match[1]})",
            escaped,
        )

        with summary.open("a") as output:
            output.write(f"* {linked}\n")

    if not REPOSITORY.fullmatch(repository) or not token:
        raise RebaseError("Repository or rebase credentials are invalid")

    GIT_AUTH = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    state = load_state(repository, default_branch, int(os.environ["GITHUB_RUN_ID"]))
    pages = api(f"repos/{repository}/pulls?state=open&per_page=100", paginate=True)
    prs = normalize_prs(repository, pages)
    skipped = [
        item["number"] for page in pages for item in page
        if item["head"]["repo"] is None or item["head"]["repo"]["full_name"] != repository
    ]

    with summary.open("a") as output:
        output.write("## Automatic PR rebase\n\n")

    for number in skipped:
        report(f"PR #{number}: skipped because its head is a fork or is unavailable")

    with tempfile.TemporaryDirectory(prefix="auto-rebase-", dir=os.environ["RUNNER_TEMP"]) as temporary:
        repo = Path(temporary)
        git(repo, "init", "--quiet")
        git(repo, "config", "user.name", "github-actions[bot]")
        git(repo, "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
        git(repo, "remote", "add", "origin", f"https://github.com/{repository}.git")
        git(repo, "fetch", "--no-tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
        refresh_refs(repo, prs)
        messages, failed = reconcile(repo, repository, prs, state, state_path, report)

    if not messages and not skipped:
        report("No eligible same-repository pull requests.")

    if failed:
        report("Failed: operational errors prevented complete reconciliation.")
    elif any("needs manual attention" in message for message in messages):
        report("Completed with PRs needing manual attention. Blocked branches were not updated.")
    else:
        report("Completed: all eligible PRs are up to date.")

    return 1 if failed else 0


def run() -> int:
    """Keep fatal operational failures visible in both logs and the job summary."""
    try:
        return main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError, RebaseError) as error:
        print(f"::error::Automatic PR rebase failed: {error}", file=sys.stderr)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")

        if summary:
            try:
                with Path(summary).open("a") as output:
                    output.write(
                        "\n## Automatic PR rebase failure\n\n"
                        "* Failed: an operational error prevented complete reconciliation. See step logs.\n",
                    )
            except OSError as summary_error:
                print(f"::error::Could not write rebase failure summary: {summary_error}", file=sys.stderr)

        return 1


if __name__ == "__main__":
    sys.exit(run())
