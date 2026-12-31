#!/usr/bin/env python3
"""Apply the Action checker's verified candidates to their exact source lines."""

#
# Details:
#   Reads the NUL-delimited plan produced by check-action-updates.sh. Only
#   existing regular workflow and local action metadata files can be changed.
#   A stale or malformed plan fails before any source file is written.
#
# Callers:
#   GitHub Actions:
#     - `.github/workflows/action-updates.yml`.
#

from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.checks.agentic_workflow import action_lines, verify_frontmatter_hash, verify_lock  # noqa: E402


ROOT = Path(".")
REPORT = ROOT / "build/action-updates"
SHA = re.compile(r"[0-9a-f]{40}\Z")
VERSION = re.compile(r"v?[0-9]+(?:\.[0-9]+){0,2}\Z")
ACTION = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z")


def version_parts(version: str) -> tuple[int, ...]:
    """Compare equivalent one-, two-, and three-component versions."""
    parts = tuple(int(part) for part in version.removeprefix("v").split("."))

    return parts + (0,) * (3 - len(parts))


def allowed_path(name: str) -> Path:
    """Reject paths outside the checker's inventory or involving symlinks."""
    path = Path(name)
    parts = path.parts

    workflow = (
        len(parts) == 3 and parts[:2] == (".github", "workflows")
        and path.suffix in (".yml", ".yaml", ".md")
        and not path.name.endswith((".lock.yml", ".lock.yaml"))
    )
    action = (
        len(parts) >= 4 and parts[:2] == (".github", "actions")
        and path.name in ("action.yml", "action.yaml")
    )

    if path.is_absolute() or ".." in parts or not (workflow or action):
        raise ValueError(f"Unexpected Action source path: {name}")

    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise ValueError(f"Symlinked Action source: {name}")

    if not path.is_file():
        raise ValueError(f"Missing Action source: {name}")

    return path


def prepare() -> None:
    """Validate all candidates, then update the exact matching references."""
    data = (REPORT / "plan").read_bytes()

    if data and not data.endswith(b"\0"):
        raise ValueError("Incomplete Action update plan")

    fields = data[:-1].split(b"\0") if data else []

    if len(fields) % 6:
        raise ValueError("Malformed Action update plan")

    files: dict[Path, list[str]] = {}
    seen: set[tuple[Path, int]] = set()
    changes: set[tuple[str, str, str, str, str]] = set()
    agentic: dict[Path, dict[tuple[str, str, str, str, str], int]] = {}

    for index in range(0, len(fields), 6):
        action, old_version, old_sha, new_version, new_sha, source = (
            field.decode("utf-8") for field in fields[index:index + 6]
        )

        if not (ACTION.fullmatch(action) and VERSION.fullmatch(old_version)
                and VERSION.fullmatch(new_version) and SHA.fullmatch(old_sha)
                and SHA.fullmatch(new_sha)):
            raise ValueError(f"Invalid candidate for {action}")

        old_parts = version_parts(old_version)
        new_parts = version_parts(new_version)

        if new_parts < old_parts:
            raise ValueError(f"Action candidate would downgrade {action}")

        filename, separator, line_number = source.rpartition(":")

        if not separator or not line_number.isdecimal() or int(line_number) < 1:
            raise ValueError(f"Invalid Action source location: {source}")

        path = allowed_path(filename)
        line_index = int(line_number) - 1
        location = (path, line_index)

        if location in seen:
            raise ValueError(f"Duplicate Action source location: {source}")

        seen.add(location)
        lines = files.setdefault(path, path.read_bytes().decode("utf-8").splitlines(keepends=True))

        if line_index >= len(lines):
            raise ValueError(f"Stale Action source location: {source}")

        if path.suffix == ".md" and line_index + 1 not in action_lines(path):
            raise ValueError(f"Action source is not in workflow frontmatter: {source}")

        pattern = re.compile(
            rf"(\buses:\s*{re.escape(action)}@){re.escape(old_sha)}"
            rf"(\s+#\s*){re.escape(old_version)}(?=\s|$)"
        )
        lines[line_index], count = pattern.subn(
            lambda match: f"{match.group(1)}{new_sha}{match.group(2)}{new_version}",
            lines[line_index],
        )

        if count != 1:
            raise ValueError(f"Action source no longer matches plan: {source}")

        changes.add((action, old_version, old_sha, new_version, new_sha))
        if path.suffix == ".md":
            lock = path.with_suffix(".lock.yml")

            if lock.is_symlink() or not lock.is_file():
                raise ValueError(f"Missing regular generated workflow: {lock}")

            key = (action, old_version, old_sha, new_version, new_sha)
            per_file = agentic.setdefault(path, {})
            per_file[key] = per_file.get(key, 0) + 1

    template = (ROOT / ".github/pull_request_template.md").read_text()
    summary = (
        "* Update GitHub Action version comments and immutable commit pins.\n"
        "* Review upstream release notes, including major upgrades and moved tags."
    )
    details = "\n".join(
        f"* `{action}`: `{old}` (`{old_sha}`) → `{new}` (`{new_sha}`)"
        for action, old, old_sha, new, new_sha in sorted(changes)
    )
    body = template.replace("* Describe the change\n* Explain why it is needed", summary)
    body = body.replace(
        "## Validation",
        f"### Action updates\n\n{details}\n\n"
        "Review release notes and compatibility; normal PR CI validates the "
        "proposed workflow changes. This automated preparation does not prove "
        "runtime compatibility.\n\n## Validation",
        1,
    )

    for path, lines in files.items():
        path.write_bytes("".join(lines).encode("utf-8"))

    prepared = {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }
    (REPORT / "prepared-files.json").write_text(json.dumps(prepared))
    agentic_plan = []
    for path, updates in agentic.items():
        agentic_plan.append({
            "source": str(path),
            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "changes": [
                {"action": action, "old_version": old_version, "old_sha": old_sha,
                 "new_version": new_version, "new_sha": new_sha, "count": count}
                for (action, old_version, old_sha, new_version, new_sha), count in updates.items()
            ],
        })

    (REPORT / "agentic-changes.json").write_text(json.dumps(agentic_plan))
    (REPORT / "pr.md").write_text(body)


def verify_agentic() -> None:
    """Verify prepared sources and regenerated locks before publication."""
    (REPORT / "agentic-allowed").unlink(missing_ok=True)
    (REPORT / "prepared-allowed").unlink(missing_ok=True)
    prepared = json.loads((REPORT / "prepared-files.json").read_text())

    if not isinstance(prepared, dict):
        raise ValueError("Invalid prepared Action source list")

    for name, fingerprint in prepared.items():
        path = allowed_path(name)

        if hashlib.sha256(path.read_bytes()).hexdigest() != fingerprint:
            raise ValueError(f"Action source changed after preparation: {path}")

    prepared_allowed = b"".join(name.encode() + b"\0" for name in prepared)
    plan = json.loads((REPORT / "agentic-changes.json").read_text())

    if not isinstance(plan, list):
        raise ValueError("Invalid agentic update plan")

    if not plan:
        (REPORT / "agentic-allowed").write_bytes(b"")
        (REPORT / "prepared-allowed").write_bytes(prepared_allowed)
        return

    if not (REPORT / "agentic-compiler-ready").is_file() or not (REPORT / "agentic-compiled").is_file():
        raise ValueError("Pinned compiler did not complete both compilation phases")

    source_sha = os.environ.get("SOURCE_SHA", "")

    if not SHA.fullmatch(source_sha):
        raise ValueError("Invalid source commit")

    allowed = []
    seen: set[Path] = set()
    for entry in plan:
        path = allowed_path(entry["source"])
        lock = path.with_suffix(".lock.yml")

        if path.suffix != ".md" or path in seen or lock.is_symlink() or not lock.is_file() or not entry["changes"]:
            raise ValueError(f"Invalid agentic workflow pair: {path}")

        seen.add(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["source_sha256"]:
            raise ValueError(f"Agentic source changed after preparation: {path}")

        original_source = subprocess.run(
            ["git", "show", f"{source_sha}:{path}"], capture_output=True, check=True,
        ).stdout

        if original_source == path.read_bytes():
            raise ValueError(f"Agentic source did not change: {path}")

        original = subprocess.run(
            ["git", "show", f"{source_sha}:{lock}"], capture_output=True, check=True,
        ).stdout

        with tempfile.TemporaryDirectory(prefix="agentic-lock-") as directory:
            baseline = Path(directory) / "baseline.lock.yml"
            baseline.write_bytes(original)
            verify_frontmatter_hash(path, lock)
            verify_lock(baseline, lock, entry["changes"])

        if original == lock.read_bytes():
            raise ValueError(f"Generated workflow did not change: {lock}")

        allowed.extend((str(path), str(lock)))

    (REPORT / "agentic-allowed").write_bytes(
        b"".join(path.encode() + b"\0" for path in allowed)
    )
    (REPORT / "prepared-allowed").write_bytes(prepared_allowed)


if __name__ == "__main__":
    try:
        if len(sys.argv) == 1:
            prepare()
        elif sys.argv[1:] == ["verify-agentic"]:
            verify_agentic()
        else:
            raise ValueError("Unsupported Action update preparation mode")
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"::error::Action update preparation failed: {error}", file=sys.stderr)
        sys.exit(1)
