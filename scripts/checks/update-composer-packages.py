#!/usr/bin/env python3
"""Discover Composer updates and prepare same-major package updates."""

#
# Usage:
#   From the repository root inside the PHP development container:
#     python3 scripts/checks/update-composer-packages.py discover
#     python3 scripts/checks/update-composer-packages.py tools
#     python3 scripts/checks/update-composer-packages.py application
#     python3 scripts/checks/update-composer-packages.py report
#
# Requirements:
#   Python 3, Composer, and network access.
#
# Details:
#   Discovery runs Composer outdated against each root/tool lockfile and writes
#   plans under ignored build/composer-updates/. Composer scripts and plugins
#   are disabled. Composer always uses composer.json; symlinked package
#   inputs/directories are rejected.
#
# Callers:
#   Scripts:
#     - `scripts/ci/package-maintenance.sh` invokes the individual phases.
#   GitHub Actions:
#     - `.github/workflows/composer-updates.yml` runs the phases via that helper,
#       committing validated tool changes before application updates.

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


REPORTS = Path("build/composer-updates")
STABLE = re.compile(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
NAME = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+")


def version(value):
    match = STABLE.fullmatch(value)

    return tuple(int(part) for part in match.groups()) if match else None


def load(path):
    return json.loads(path.read_text())


def composer(project, *arguments):
    command = [
        "composer", f"--working-dir={project}", "--no-interaction", "--no-plugins", "--no-scripts",
        *arguments,
    ]
    result = subprocess.run(
        command, env=dict(os.environ, COMPOSER="composer.json"),
        capture_output=True, text=True, check=False, timeout=600,
    )

    if result.returncode:
        raise ValueError(f"Composer failed in {project}:\n{result.stdout}{result.stderr}")

    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")

    return result.stdout


def projects():
    manifests = [Path("composer.json"), *sorted(Path("tools").glob("*/composer.json"))]

    for path in manifests:
        if any(candidate.is_symlink() for candidate in (path, path.with_suffix(".lock"), *path.parents)):
            raise ValueError(f"Symlinked Composer inputs require manual review: {path}")

        if not path.is_file() or not path.with_suffix(".lock").is_file():
            raise ValueError(f"Missing Composer manifest/lock: {path}")

    return [path.parent for path in manifests]


def packages(project):
    lock = load(project / "composer.lock")

    return {item["name"]: item for item in lock["packages"] + lock.get("packages-dev", [])}


def inventory(project, level):
    arguments = ["outdated", "--locked", "--format=json"]

    if level == "latest":
        arguments.extend(["--all", "--ignore-platform-reqs"])
    elif level == "minor":
        arguments.append("--minor-only")
    elif level == "patch":
        arguments.append("--patch-only")
    else:
        raise ValueError(f"Invalid Composer discovery level: {level}")

    payload = json.loads(composer(project, *arguments))
    entries = payload.get("locked") if isinstance(payload, dict) else None

    if not isinstance(entries, list):
        raise ValueError(f"Invalid Composer discovery inventory: {level}: {project}")

    packages_by_name = {}

    for item in entries:
        if not isinstance(item, dict):
            raise ValueError(f"Invalid package discovery: {level}: {project}")

        name, latest = item.get("name"), item.get("latest")

        if (not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(latest, str)
                or name in packages_by_name):
            raise ValueError(f"Invalid package discovery: {level}: {project}")

        packages_by_name[name] = item

    return packages_by_name


def discover():
    majors = []

    for project in projects():
        before = packages(project)
        latest, minor, patch = (inventory(project, level) for level in ("latest", "minor", "patch"))
        manifest = load(project / "composer.json")
        symfony = manifest.get("extra", {}).get("symfony", {}).get("require", "")
        symfony_line = re.fullmatch(r"(\d+)\.(\d+)\.\*", symfony)
        pins = {}

        for name, item in latest.items():
            old = version(before[name]["version"])
            new = version(item["latest"])

            if old and new and new[0] > old[0]:
                majors.append({"project": str(project), "package": name,
                               "installed": before[name]["version"], "latest": item["latest"]})

        for section in ("require", "require-dev"):
            for name, constraint in manifest.get(section, {}).items():
                if name not in before or not STABLE.fullmatch(constraint):
                    continue

                old = version(before[name]["version"])

                if old is None or old != version(constraint):
                    raise ValueError(f"Exact pin/lock drift in {project}: {name}")

                governed = bool(symfony_line and name.startswith("symfony/")
                                and old[:2] == tuple(map(int, symfony_line.groups())))
                candidate = (patch if governed else minor).get(name)

                if not candidate:
                    continue

                new = version(candidate["latest"])

                if new is None or new[0] != old[0] or new <= old or (governed and new[:2] != old[:2]):
                    raise ValueError(f"Unexpected non-major candidate: {project}: {name}")

                pins[name] = {"section": section, "version": candidate["latest"].removeprefix("v")}

        identifier = hashlib.sha256(str(project).encode()).hexdigest()
        (REPORTS / f"plan-{identifier}.json").write_text(json.dumps({
            "manifest": manifest, "packages": before, "pins": pins, "symfony": symfony,
        }))

    (REPORTS / "majors.json").write_text(json.dumps(majors, indent=2))

    print(f"Discovered {len(majors)} package/project major-upgrade candidates.")


def update(project):
    identifier = hashlib.sha256(str(project).encode()).hexdigest()
    plan = load(REPORTS / f"plan-{identifier}.json")
    expected = plan["manifest"]
    before = plan["packages"]

    if load(project / "composer.json") != expected or packages(project) != before:
        raise ValueError(f"Project changed after discovery: {project}")

    for name, pin in plan["pins"].items():
        arguments = ["require", "--no-update", f"{name}:{pin['version']}"]

        if pin["section"] == "require-dev":
            arguments.append("--dev")

        composer(project, *arguments)
        expected[pin["section"]][name] = pin["version"]

    direct = expected.get("require", {}) | expected.get("require-dev", {})
    constraints = []
    symfony_line = re.fullmatch(r"(\d+)\.(\d+)\.\*", plan["symfony"])

    for name, package in before.items():
        old = version(package["version"])

        if old is None:
            continue

        upper = f"{old[0] + 1}.0.0"

        if symfony_line and name.startswith("symfony/") and old[:2] == tuple(map(int, symfony_line.groups())):
            upper = f"{old[0]}.{old[1] + 1}.0"

        bounds = f">={package['version'].removeprefix('v')} <{upper}"
        # Distribute bounds across OR alternatives so temporary direct constraints
        # remain subsets of their original ranges, including restrictive tilde pins.
        bounded = " || ".join(
            f"{alternative.strip()}, {bounds}" for alternative in re.split(r"\|\|?", direct[name])
        ) if name in direct else bounds
        constraints.extend(["--with", f"{name}:{bounded}"])

    composer(project, "update", "--with-all-dependencies", "--prefer-stable", "--no-install", *constraints)

    after = packages(project)

    if load(project / "composer.json") != expected:
        raise ValueError(f"Unexpected manifest edit in {project}")

    changes = []

    for name in sorted(before.keys() | after.keys()):
        previous, current = before.get(name), after.get(name)

        if previous == current:
            continue

        if previous and current and previous["version"] != current["version"]:
            old, new = version(previous["version"]), version(current["version"])

            if old is None or new is None or new[0] != old[0] or new < old:
                raise ValueError(f"Major, prerelease or downgrade blocked: {project}: {name}")

            if symfony_line and name.startswith("symfony/") and old[:2] == tuple(map(int, symfony_line.groups())):
                if new[:2] != old[:2]:
                    raise ValueError(f"Symfony release-line change blocked: {project}: {name}")

        if current and not previous and version(current["version"]) is None:
            raise ValueError(f"New unstable dependency requires manual review: {project}: {name}")

        changes.append({
            "name": name,
            "before": previous["version"] if previous else None,
            "after": current["version"] if current else None,
            "direct": name in direct,
        })

    composer(project, "validate", "--no-check-publish", "--no-check-version")
    composer(project, "audit", "--locked", "--abandoned=ignore")

    (REPORTS / f"changes-{identifier}.json").write_text(json.dumps(changes))

    if changes:
        print("\n".join(f"{project}: {describe_change(change)}" for change in changes))
    else:
        print(f"No package updates: {project}")


def describe_change(change):
    before, after = change["before"], change["after"]

    if before is None:
        description = f"added {after}"
    elif after is None:
        description = f"removed {before}"
    elif before == after:
        description = f"{before} (lock metadata or reference changed)"
    else:
        description = f"{before} -> {after}"

    return f"* `{change['name']}`: {description}"


def report():
    sections = []
    total = 0

    for project in projects():
        identifier = hashlib.sha256(str(project).encode()).hexdigest()
        changes = load(REPORTS / f"changes-{identifier}.json")

        if not changes:
            continue

        total += len(changes)
        direct = [change for change in changes if change["direct"]]
        transitive = [change for change in changes if not change["direct"]]
        label = "Application" if str(project) == "." else f"Tools: {project}"
        section = [f"<details>\n<summary>{label}: {len(changes)} changed "
                   f"({len(direct)} direct, {len(transitive)} transitive)</summary>\n"]

        for heading, items in (("Direct dependencies", direct), ("Transitive dependencies", transitive)):
            if items:
                section.extend([f"**{heading}**\n", *map(describe_change, items), ""])

        section.append("</details>")
        sections.append("\n".join(section))

    run = os.environ["UPDATE_RUN_URL"]
    details = "\n\n".join(sections) if sections else "No package updates."
    project_label = "project" if len(sections) == 1 else "projects"
    template = Path(".github/pull_request_template.md").read_text()

    body = template.replace("* Describe the change", "* Update compatible Composer minor/patch releases.")
    body = body.replace("* Explain why it is needed", "* Keep application and tooling dependencies current.\n\n"
                        + f"{total} changed package entries across {len(sections)} Composer {project_label}. "
                        + "Expand a project to review its direct and transitive changes.\n\n"
                        + details + "\n\n**Before merging:** Review dependency changes and release notes, "
                        + "then confirm normal PR CI passes. Review major upgrades separately in the tracking issue "
                        + f"when one exists.\n\nDiscovery and validation: {run}")
    body = body.replace("## Validation", """## Validation

Each Composer project: `composer validate --no-check-publish --no-check-version`
and `composer audit --locked --abandoned=ignore` passed inside the development
container, with plugins/scripts disabled. Any tool updates were committed separately
before application updates. Major upgrades were excluded; see the tracking issue.
Application tests, static analysis and image scans await normal PR CI.
""", 1)

    (REPORTS / "pr.md").write_text(body)
    (REPORTS / "changes.md").write_text(details)


def main():
    if sys.argv[1:] not in (["discover"], ["tools"], ["application"], ["report"]):
        raise ValueError("Usage: update-composer-packages.py {discover|tools|application|report}")

    REPORTS.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1]

    if mode == "discover":
        discover()
    elif mode == "report":
        report()
    else:
        for project in projects():
            if (str(project) == ".") == (mode == "application"):
                update(project)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"Composer package automation failed: {error}", file=sys.stderr)
        sys.exit(1)
