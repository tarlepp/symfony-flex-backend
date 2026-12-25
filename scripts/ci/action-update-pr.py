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
import re
import sys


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
        and path.suffix in (".yml", ".yaml")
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

    (REPORT / "pr.md").write_text(body)


if __name__ == "__main__":
    try:
        prepare()
    except (OSError, UnicodeError, ValueError) as error:
        print(f"::error::Action update preparation failed: {error}", file=sys.stderr)
        sys.exit(1)
