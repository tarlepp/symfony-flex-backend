#!/usr/bin/env python3
"""Validate declarative workflow-tool pins and emit tab-separated inventory."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make show-workflow-tool-pins
#     make show-workflow-tool-pins TOOL_PINS_FILE=scripts/checks/workflow-validators.json
#   From the repository root inside the PHP development container:
#     python3 scripts/checks/workflow-validator-pins.py scripts/checks/workflow-validators.json
#
# Details:
#   Reads JSON data without executing it. Each output row contains a tool name,
#   tag, repository, commit, AMD64 checksum and ARM64 checksum. Invalid input
#   fails before any inventory is emitted. All four supported validators must
#   be present; unknown validator keys are rejected.
#
# Callers:
#   Makefile:
#     - `show-workflow-tool-pins` target prints validated TSV.
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads execution pins.
#     - `scripts/checks/check-action-updates.sh` inventories release pins.

import json
from pathlib import Path
import re
import sys


def unique_object(pairs):
    """Reject duplicate keys instead of silently accepting the last value."""
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key}")

        result[key] = value

    return result


def inventory(path):
    """Validate all records before returning the shell-safe inventory rows."""
    pins = json.loads(path.read_text(), object_pairs_hook=unique_object)

    if not isinstance(pins, dict) or not pins:
        raise ValueError("Expected a nonempty object of workflow tool pins")

    required = {"ACTIONLINT", "SHELLCHECK", "VALIDATOR", "ZIZMOR"}
    missing = required - pins.keys()
    unexpected = pins.keys() - required

    if missing:
        raise ValueError(f"Missing workflow validator pins: {', '.join(sorted(missing))}")

    if unexpected:
        raise ValueError(f"Unexpected workflow validator pins: {', '.join(sorted(unexpected))}")

    rows = []

    for name, pin in pins.items():
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
            raise ValueError(f"Invalid tool name: {name}")

        if not isinstance(pin, dict) or set(pin) != {"repository", "tag", "commit", "sha256"}:
            raise ValueError(f"{name}: expected repository, tag, commit and sha256 fields")

        for field, pattern in (
            ("repository", r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"),
            ("tag", r"v[0-9]+\.[0-9]+\.[0-9]+"),
            ("commit", r"[0-9a-f]{40}"),
        ):
            if not isinstance(pin[field], str) or not re.fullmatch(pattern, pin[field]):
                raise ValueError(f"{name}: invalid {field}")

        checksums = pin["sha256"]

        if not isinstance(checksums, dict) or set(checksums) != {"amd64", "arm64"}:
            raise ValueError(f"{name}: expected amd64 and arm64 checksums")

        for arch, checksum in checksums.items():
            if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                raise ValueError(f"{name}: invalid {arch} checksum")

        rows.append("\t".join((
            name, pin["tag"], pin["repository"], pin["commit"],
            checksums["amd64"], checksums["arm64"],
        )))

    return rows


def main():
    """Report input errors explicitly and keep failed inventory output empty."""
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <tool-pins.json>", file=sys.stderr)

        return 64

    try:
        rows = inventory(Path(sys.argv[1]))
    except (OSError, ValueError) as error:
        print(f"Invalid workflow tool pins in {sys.argv[1]}: {error}", file=sys.stderr)

        return 2

    print("\n".join(rows))

    return 0


if __name__ == "__main__":
    sys.exit(main())
