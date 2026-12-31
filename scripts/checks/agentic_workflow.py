#!/usr/bin/env python3
"""Identify Action references in agentic workflow frontmatter."""

#
# Details:
#   Markdown without frontmatter is ignored. YAML scalar content, including
#   shell scripts, is not interpreted as workflow structure. Fingerprint
#   verification rejects imports and body template expressions.
#
# Callers:
#   Scripts:
#     - `scripts/checks/check-action-updates.sh`.
#     - `scripts/ci/action-update-pr.py`.
#

from pathlib import Path
from collections import Counter
import hashlib
import json
import re
import sys

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

PIN = re.compile(
    r"\buses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)@([0-9a-f]{40})"
    r"\s+#\s*(v?[0-9]+(?:\.[0-9]+){0,2})(?=\s|$)"
)
CATALOG_PIN = re.compile(
    r"^#   - ([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)@([0-9a-f]{40})"
    r"\s+#\s*(v?[0-9]+(?:\.[0-9]+){0,2})(?=\s|$)"
)
VERSION = re.compile(r"v?[0-9]+(?:\.[0-9]+){0,2}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
ACTION = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z")


def yaml_action_lines(text: str, offset: int = 0) -> set[int]:
    """Return source lines containing YAML uses keys, excluding scalar bodies."""
    try:
        root = yaml.compose(text)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid workflow YAML: {error}") from error
    result: set[int] = set()
    visited: set[int] = set()

    def visit(node: Node) -> None:
        if id(node) in visited:
            return

        visited.add(id(node))

        if isinstance(node, MappingNode):
            for key, value in node.value:
                if isinstance(key, ScalarNode) and key.value == "uses" and isinstance(value, ScalarNode):
                    result.add(key.start_mark.line + 1 + offset)

                visit(value)
        elif isinstance(node, SequenceNode):
            for value in node.value:
                visit(value)

    if root is not None:
        visit(root)

    return result


def action_lines(path: Path) -> set[int]:
    """Return one-based source lines for YAML uses keys in frontmatter."""
    lines = path.read_text().splitlines(keepends=True)

    if not lines or lines[0].strip() != "---":
        return set()

    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)

    if end is None:
        raise ValueError(f"Unterminated frontmatter: {path}")

    return yaml_action_lines("".join(lines[1:end]), offset=1)


def compiler_actions(directory: Path) -> list[tuple[str, str, str, str]]:
    """List manifest pins not explicitly authored in their paired source."""
    records: list[tuple[str, str, str, str]] = []

    for lock in sorted(directory.glob("*.lock.yml")):
        source = lock.with_name(lock.name.removesuffix(".lock.yml") + ".md")

        if lock.is_symlink() or source.is_symlink() or not source.is_file():
            raise ValueError(f"Missing regular agentic workflow pair: {lock}")

        lines = source.read_text().splitlines()
        authored: Counter[tuple[str, str, str]] = Counter()

        for line in action_lines(source):
            match = PIN.search(lines[line - 1])

            if match:
                authored[(match.group(1), match.group(2), match.group(3))] += 1

        lock_text = lock.read_text()
        lock_lines = lock_text.splitlines(keepends=True)
        if len(lock_lines) < 2:
            raise ValueError(f"Missing compiler manifest: {lock}")

        metadata_line, manifest_line = lock_lines[:2]
        generated: Counter[tuple[str, str, str]] = Counter()

        for line in yaml_action_lines(lock_text):
            match = PIN.search(lock_lines[line - 1])

            if match:
                generated[(match.group(1), match.group(2), match.group(3))] += 1

        if not metadata_line.startswith("# gh-aw-metadata: ") or not manifest_line.startswith("# gh-aw-manifest: "):
            raise ValueError(f"Missing compiler manifest: {lock}")

        metadata = json.loads(metadata_line.removeprefix("# gh-aw-metadata: "))
        manifest = json.loads(manifest_line.removeprefix("# gh-aw-manifest: "))

        if not isinstance(metadata, dict) or not isinstance(manifest, dict) or not isinstance(manifest.get("actions"), list):
            raise ValueError(f"Invalid compiler manifest: {lock}")

        for item in manifest["actions"]:
            if not isinstance(item, dict):
                raise ValueError(f"Invalid compiler action: {lock}")

            repo, sha, version = item.get("repo"), item.get("sha"), item.get("version")

            if repo == "github/gh-aw/actions/setup" and version == sha:
                version = metadata.get("compiler_version")

            if not (isinstance(repo, str) and ACTION.fullmatch(repo)
                    and isinstance(sha, str) and SHA.fullmatch(sha)
                    and isinstance(version, str) and VERSION.fullmatch(version)):
                raise ValueError(f"Invalid compiler action pin: {lock}")

            key = (repo, sha, version)
            if not authored[key] or generated[key] > authored[key]:
                records.append((repo, version, sha, f"compiler-owned:{lock}"))

    return records


def verify_frontmatter_hash(source: Path, lock: Path) -> None:
    """Verify the pinned compiler's hash for workflows without hash imports."""
    content = source.read_bytes().decode("utf-8").replace("\r\n", "\n")
    lines = content.split("\n")

    if not lines or lines[0].strip() != "---":
        raise ValueError(f"Missing agentic frontmatter: {source}")

    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)

    if end is None:
        raise ValueError(f"Unterminated frontmatter: {source}")

    frontmatter = "\n".join(lines[1:end]).strip()
    body = "\n".join(lines[end + 1:])
    try:
        parsed = yaml.safe_load(frontmatter)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid frontmatter in {source}: {error}") from error

    if not isinstance(parsed, dict) or "imports" in parsed or "inlined-imports" in parsed:
        raise ValueError(f"Unsupported agentic hash imports: {source}")

    if re.search(r"(?m)^[ \t]*imports:", frontmatter) or "${{" in body:
        raise ValueError(f"Unsupported agentic hash inputs: {source}")

    canonical = json.dumps(
        {"frontmatter-text": frontmatter}, separators=(",", ":"), ensure_ascii=False,
    ).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    expected = hashlib.sha256(canonical.encode()).hexdigest()
    first_line = lock.read_text().splitlines()[0]

    if not first_line.startswith("# gh-aw-metadata: "):
        raise ValueError(f"Missing generated lock metadata: {lock}")

    metadata = json.loads(first_line.removeprefix("# gh-aw-metadata: "))
    if not isinstance(metadata, dict) or metadata.get("frontmatter_hash") != expected:
        raise ValueError(f"Generated workflow fingerprint does not match source: {lock}")


def verify_lock(before: Path, after: Path, changes: list[dict[str, object]]) -> None:
    """Reject generated changes other than the planned authored references."""
    replacements: dict[tuple[str, str, str], str] = {}
    expected: dict[str, int] = {}

    for index, change in enumerate(changes):
        action, old_sha, old_version, new_sha, new_version, count = (
            change[key] for key in ("action", "old_sha", "old_version", "new_sha", "new_version", "count")
        )

        if not (isinstance(action, str) and ACTION.fullmatch(action)
                and isinstance(old_sha, str) and SHA.fullmatch(old_sha)
                and isinstance(new_sha, str) and SHA.fullmatch(new_sha)
                and isinstance(old_version, str) and VERSION.fullmatch(old_version)
                and isinstance(new_version, str) and VERSION.fullmatch(new_version)
                and isinstance(count, int) and not isinstance(count, bool) and count > 0):
            raise ValueError("Invalid compiled lock change")

        marker = f"planned-{index}"
        old = (action, old_sha, old_version)
        new = (action, new_sha, new_version)

        if old in replacements or new in replacements:
            raise ValueError("Overlapping compiled lock changes")

        replacements[old] = marker
        replacements[new] = marker
        expected[marker] = count

    def normalized(path: Path) -> tuple[
        dict[str, object], dict[str, object], set[str], list[str], dict[str, list[int]],
        dict[str, list[int]], Counter[str], Counter[str],
    ]:
        lines = path.read_text().splitlines(keepends=True)

        if len(lines) < 2 or not lines[0].startswith("# gh-aw-metadata: ") or not lines[1].startswith("# gh-aw-manifest: "):
            raise ValueError(f"Missing generated lock metadata: {path}")

        metadata = json.loads(lines[0].removeprefix("# gh-aw-metadata: "))
        manifest = json.loads(lines[1].removeprefix("# gh-aw-manifest: "))

        if not isinstance(metadata, dict) or not isinstance(manifest, dict) or not isinstance(manifest.get("actions"), list):
            raise ValueError(f"Invalid generated lock metadata: {path}")

        if not isinstance(metadata.pop("frontmatter_hash", None), str):
            raise ValueError(f"Missing frontmatter hash: {path}")

        actions: set[str] = set()
        unplanned_actions: Counter[str] = Counter()
        unplanned_catalog: Counter[str] = Counter()
        metadata_counts = {marker: [0, 0, 0, 0] for marker in expected}

        for item in manifest.pop("actions"):
            if not isinstance(item, dict):
                raise ValueError(f"Invalid generated action: {path}")

            action, sha, version = item.get("repo"), item.get("sha"), item.get("version")
            if not (isinstance(action, str) and isinstance(sha, str) and isinstance(version, str)):
                raise ValueError(f"Invalid generated action pin: {path}")

            marker = replacements.get((action, sha, version))
            if marker:
                change = changes[int(marker.removeprefix("planned-"))]
                side = 0 if (sha, version) == (change["old_sha"], change["old_version"]) else 1
                metadata_counts[marker][side] += 1
                item = {**item, "sha": marker, "version": marker}
            else:
                unplanned_actions[json.dumps(item, sort_keys=True)] += 1

            actions.add(json.dumps(item, sort_keys=True))

        counts = {marker: [0, 0] for marker in expected}
        body: list[str] = []
        catalog: set[str] = set()
        in_catalog = False
        action_line_numbers = yaml_action_lines("".join(lines))

        for line_number, line in enumerate(lines[2:], start=3):
            if line == "# Custom actions used:\n":
                in_catalog = True
                body.append(line)
                continue

            if in_catalog and not line.startswith("#   - "):
                in_catalog = False

            match = CATALOG_PIN.search(line) if in_catalog else (
                PIN.search(line) if line_number in action_line_numbers else None
            )
            if match:
                action, sha, version = match.groups()
                marker = replacements.get((action, sha, version))
                if marker:
                    prefix = "#   - " if in_catalog else "uses: "
                    replacement = f"{prefix}{action}@{marker} # {marker}"
                    line = line[:match.start()] + replacement + line[match.end():]
                    change = changes[int(marker.removeprefix("planned-"))]
                    side = 0 if (sha, version) == (change["old_sha"], change["old_version"]) else 1
                    if in_catalog:
                        metadata_counts[marker][side + 2] += 1
                    else:
                        counts[marker][side] += 1

            if in_catalog:
                catalog.add(line)
                if not match or not marker:
                    unplanned_catalog[line] += 1
            else:
                body.append(line)

        manifest["actions"] = sorted(actions)
        return metadata, manifest, catalog, body, counts, metadata_counts, unplanned_actions, unplanned_catalog

    old_meta, old_manifest, old_catalog, old_body, old_counts, old_metadata_counts, old_actions, old_unplanned = normalized(before)
    new_meta, new_manifest, new_catalog, new_body, new_counts, new_metadata_counts, new_actions, new_unplanned = normalized(after)

    for marker, count in expected.items():
        if old_counts[marker][0] != count:
            change = changes[int(marker.removeprefix("planned-"))]
            raise ValueError(
                f"Shared or expanded generated references cannot be verified for "
                f"{change['action']}@{change['old_version']} in {after}: "
                f"{count} planned, {old_counts[marker][0]} generated"
            )

    if (old_meta, old_manifest, old_catalog, old_body, old_actions, old_unplanned) != (
        new_meta, new_manifest, new_catalog, new_body, new_actions, new_unplanned
    ):
        raise ValueError(f"Unexpected generated workflow changes: {after}")

    if any(old_counts[marker][0] - new_counts[marker][0] != count
           or new_counts[marker][1] - old_counts[marker][1] != count
           for marker, count in expected.items()):
        raise ValueError(f"Generated workflow reference count differs from source plan: {after}")

    for marker in expected:
        for side in range(2):
            presence_change = int(new_counts[marker][side] > 0) - int(old_counts[marker][side] > 0)
            for offset in (0, 2):
                if new_metadata_counts[marker][side + offset] - old_metadata_counts[marker][side + offset] != presence_change:
                    raise ValueError(f"Unexpected generated action metadata: {after}")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--compiler-actions":
            for record in compiler_actions(Path(sys.argv[2])):
                print("\t".join(record))
        elif len(sys.argv) == 2:
            for line in sorted(action_lines(Path(sys.argv[1]))):
                print(line)
        elif len(sys.argv) == 5 and sys.argv[1] == "--verify-lock":
            changes = json.loads(Path(sys.argv[4]).read_text())

            if not isinstance(changes, list):
                raise ValueError("Invalid compiled lock change list")

            verify_lock(Path(sys.argv[2]), Path(sys.argv[3]), changes)
        else:
            raise ValueError("Expected workflow path or --compiler-actions directory")
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as error:
        print(f"Cannot parse agentic workflow: {error}", file=sys.stderr)
        sys.exit(1)
