#!/usr/bin/env python3
"""Update Flex recipes locally or propose recipe updates and installations in CI."""

#
# Usage:
#   On the Docker host or in the PHP development container:
#     make recipe-update
#     make recipe-update RECIPE=vendor/package
#   The CI workflow calls this script without arguments inside the container.
#
# Details:
#   Inspects both Flex recipe versions before each update, rejects paths that
#   need manual review, and checkpoints each successful update for Flex.
#   The workflow independently verifies the aggregate diff before publication.
#   CI can install missing recipes in isolation, without overwriting existing
#   files or running recipe scripts. Local Make usage remains update-only.
#
# Effects:
#   Flex stages one recipe locally. CI additionally commits each recipe in its
#   ephemeral checkout and writes a PR body. Failed updates can leave changes.
#
# Callers:
#   Makefile:
#     - `recipe-update` target.
#   GitHub Actions:
#     - `.github/workflows/symfony-recipe-updates.yml`.
#

import html
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile


REPORT = Path("build/recipe-updates")
ROW = re.compile(r" \* ([a-z0-9_.-]+/[a-z0-9_.-]+) \((update available|recipe not installed)\)")
NAME = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+")
REF = re.compile(r"[a-f0-9]{40,64}")
ALLOWED = ("config/", "src/", "tests/", "migrations/", "public/", "templates/", "translations/", "bin/")


class RecipeConflict(RuntimeError):
    def __init__(self, data, message, files=None):
        super().__init__(message)
        self.data = data
        self.files = files if files is not None else []


def run(*args, check=True, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, check=check, **kwargs)


def checked(*args):
    result = run(*args, check=False)

    if result.returncode:
        raise RuntimeError(f"Command failed: {args[0]} {args[1:]}\n{result.stdout}\n{result.stderr}")

    return result.stdout


def discover(*, include_missing=False):
    result = run("composer", "recipes", "--outdated", "--no-interaction", "--no-ansi", "--no-scripts", check=False)
    lines = result.stdout.splitlines()
    rows = [ROW.fullmatch(line) for line in lines if line.startswith(" * ") and "(" in line]

    if result.returncode not in (0, 1) or result.stderr.strip() or any(row is None for row in rows):
        raise RuntimeError(f"Recipe discovery failed:\n{result.stdout}\n{result.stderr}")

    if result.returncode == 1 and ("Outdated recipes." not in result.stdout or not rows):
        raise RuntimeError(f"Unexpected recipe discovery result:\n{result.stdout}\n{result.stderr}")

    if result.returncode == 0 and result.stdout.strip():
        raise RuntimeError(f"Unexpected recipe discovery result:\n{result.stdout}\n{result.stderr}")

    return [
        row.group(1) for row in rows
        if row is not None and (include_missing or row.group(2) == "update available")
    ]


def inspect(package, phar, *, local=False, install=False):
    environment = dict(os.environ, COMPOSER_PHAR=str(phar), XDEBUG_MODE="off")
    arguments = ("--install",) if install else ()
    result = run("php", "scripts/ci/inspect-recipe.php", package, *arguments, env=environment, check=False)

    if result.returncode or result.stderr.strip():
        raise RuntimeError(f"Recipe inspection failed for {package}:\n{result.stdout}\n{result.stderr}")

    data = json.loads(result.stdout)

    if (
        data["name"] != package or not REF.fullmatch(data["new_ref"]) or
        (data["old_ref"] is not None if install else not REF.fullmatch(data["old_ref"]))
    ):
        raise RuntimeError(f"Unexpected recipe references for {package}")

    if install and not set(data["manifest_keys"]) <= {"copy-from-recipe", "aliases", "conflict"}:
        raise RecipeConflict(data, f"{package} requires manual installation of recipe configurators")

    if data["copy_from_package"]:
        raise RecipeConflict(data, f"{package} copies package files and requires manual review")

    paths = set()

    for entry in data["paths"]:
        path = entry["path"]
        parts = PurePosixPath(path).parts

        if (
            not path or path == "." or path != str(PurePosixPath(path)) or path.startswith("/") or
            ".." in parts or ".git" in parts or
            "\n" in path or "\r" in path or
            (not local and not (path == ".env" or path.startswith(ALLOWED)))
        ):
            raise RecipeConflict(data, f"Recipe path requires manual review: {path!r}", [path])

        target = Path(path)

        if any(parent.is_symlink() for parent in (target, *target.parents)):
            raise RecipeConflict(data, f"Recipe path contains a symlink: {path}", [path])

        ignored = run("git", "check-ignore", "--no-index", "-q", "--", path, check=False)

        if ignored.returncode not in (0, 1):
            raise RuntimeError(f"Cannot check ignored path {path}: {ignored.stderr}")
        if ignored.returncode == 0:
            raise RecipeConflict(data, f"Recipe changes ignored path: {path}", [path])
        if entry["old_present"] and not target.exists():
            raise RecipeConflict(data, f"Recipe changes an absent file: {path}", [path])
        if target.exists():
            if install:
                raise RecipeConflict(data, f"Recipe installation would overwrite an existing file: {path}", [path])
            tracked = run("git", "ls-files", "--error-unmatch", "--", f":(literal){path}", check=False)

            if tracked.returncode not in (0, 1):
                raise RuntimeError(f"Cannot check tracked path {path}: {tracked.stderr}")
            if tracked.returncode == 1:
                raise RecipeConflict(data, f"Recipe would overwrite an untracked file: {path}", [path])

        paths.add(path)

    return data, paths


def install_one(package, phar):
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Recipe installations are restricted to the ephemeral GitHub Actions checkout")

    data, paths = inspect(package, phar, install=True)
    before = json.loads(Path("symfony.lock").read_text())

    if before.get(package, {}).get("recipe") is not None:
        raise RuntimeError(f"Recipe was installed during inspection for {package}")
    if Path(".env").exists() and Path(".env.dist").exists() and not Path(".env.local").exists():
        raise RecipeConflict(data, f"{package} installation would rename existing dotenv files")

    result = run(
        "composer", "recipes:install", package, "--force", "--verbose", "--no-interaction",
        "--no-ansi", "--no-scripts", check=False,
    )
    log = result.stdout + result.stderr
    print(log, flush=True)

    if result.returncode or re.search(r"\bwarning\b|conflicts|NOTE:|might need to|not updated because", log, re.IGNORECASE):
        raise RuntimeError(f"{package} installation requires manual review; isolated changes will not be published")

    checked("git", "add", "--all", "--", ".")
    modified = changes()
    verify_recipe_changes(package, data, paths, before, modified)
    return data, modified


def changes(include_untracked=True):
    option = "--untracked-files=all" if include_untracked else "--untracked-files=no"
    output = checked("git", "status", "--porcelain=v1", "--no-renames", option, "-z")
    paths = set()

    for item in output.split("\0"):
        if not item:
            continue
        if item[:2] in ("??",) or "R" in item[:2] or "C" in item[:2] or "U" in item[:2]:
            raise RuntimeError(f"Unexpected Git status: {item}")
        paths.add(item[3:])

    return paths


def update_one(package, phar, include_untracked):
    try:
        data, paths = inspect(package, phar, local=not include_untracked)
    except RecipeConflict as error:
        if include_untracked:
            raise

        raise RecipeConflict(
            error.data,
            f"Recipe update blocked before applying changes: {error}\n"
            "No recipe changes were applied or staged by this attempt.\n"
            "\nManual review (from the repository root inside the PHP development container;\n"
            "enter it with make bash from the Docker host):\n"
            f"  composer recipes {package}\n"
            "\nAfter reviewing the recipe paths and preserving project customizations,\n"
            "apply the recipe directly only if you accept bypassing the Make preflight guard:\n"
            f"  composer recipes:update {package}\n"
            "\nFlex may stage changes and leave conflicts; inspect git status,\n"
            "git diff --cached and git diff before committing.",
            error.files,
        ) from error

    if data["old_ref"] == data["new_ref"]:
        print(f"{package} is already up to date.")
        return data, set()

    before = json.loads(Path("symfony.lock").read_text())

    if before.get(package, {}).get("recipe", {}).get("ref") != data["old_ref"]:
        raise RuntimeError(f"Recipe baseline changed during inspection for {package}")

    if not include_untracked:
        prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stdout) else ("", "")
        print(f"Updating recipe: {prefix}{package}{reset}", flush=True)

    result = run(
        "composer", "recipes:update", package, "--no-interaction", "--no-ansi",
        "--no-scripts", "--no-changelog", check=False,
    )
    log = result.stdout + result.stderr

    conflict = "The recipe was updated but with one or more conflicts." in log
    other_warning = re.search(r"\bwarning\b|NOTE:|might need to|not updated because", log, re.IGNORECASE)

    if not result.returncode and conflict and not other_warning:
        boilerplate = {
            f"Updating recipe for {package}...",
            "Yes! Recipe updated!",
            "The recipe was updated but with one or more conflicts.",
            "Run git status to see them.",
            "After resolving, commit your changes like normal.",
        }
        details = "\n".join(line for line in log.splitlines() if line.strip() not in boilerplate).strip()

        if details:
            print(details, flush=True)

        if include_untracked:
            output = checked("git", "diff", "--name-only", "--diff-filter=U", "-z")
            conflict_files = sorted(set(filter(None, output.split("\0"))))

            if any(path not in paths or not path.isprintable() for path in conflict_files):
                raise RuntimeError(f"Unexpected conflicted paths for {package}; review the checkout")

            raise RecipeConflict(data, f"{package} has conflicts", conflict_files)

        status = run("git", "status", "--short", "--no-renames", "--untracked-files=no", check=False)
        if status.returncode:
            raise RuntimeError(f"{package} has conflicts; unable to inspect Git status:\n{status.stderr}")
        try:
            entries = parse_status_rows(status.stdout)
        except RuntimeError as error:
            raise RuntimeError(f"{package} has conflicts; {error}") from error
        prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stderr) else ("", "")
        files = format_file_rows(entries, sys.stderr, highlight_unmerged=True) if entries else "  No tracked changes reported."
        has_unmerged = any(state == "unmerged" for _, state, _ in entries)
        resolution = (
            f"{prefix}Next steps:{reset}\n"
            f"  {prefix}[1]{reset} Open each unmerged file above and resolve its conflicts, preserving customizations.\n"
            "      For text conflicts, remove <<<<<<<, ======= and >>>>>>> markers.\n"
            f"\n  {prefix}[2]{reset} Stage each reviewed resolution (replace <path> with the file path):\n"
            "      git add -A -- <path>\n"
            f"\n  {prefix}[3]{reset} Review all changes and check that git status reports no unmerged paths."
            if has_unmerged else
            "No unmerged files reported; inspect the changes and Flex diagnostics."
        )
        raise RecipeConflict(
            data,
            f"{package} has conflicts; changes remain in the checkout.\n"
            f"\n{prefix}Changed files:{reset}\n{files}\n"
            f"\n{resolution}\n"
            f"\n{prefix}Review commands:{reset}\n"
            "  git status\n"
            "  git diff\n"
            "  git diff --cached"
        )

    if result.returncode or re.search(
        r"\bwarning\b|one or more conflicts|NOTE:|might need to|not updated because",
        log, re.IGNORECASE,
    ):
        print(log, flush=True)
        raise RuntimeError(f"{package} requires manual review; changes may remain in the checkout")

    if include_untracked:
        print(log, flush=True)
    else:
        boilerplate = {
            f"Updating recipe for {package}...",
            "Yes! Recipe updated!",
            "Run git status or git diff --cached to see the changes.",
            "When you're ready, commit these changes like normal.",
        }
        details = "\n".join(line for line in log.splitlines() if line.strip() not in boilerplate).strip()

        if details:
            print(details, flush=True)

    modified = changes(include_untracked)
    verify_recipe_changes(package, data, paths, before, modified)
    return data, modified


def verify_recipe_changes(package, data, paths, before, modified):
    after = json.loads(Path("symfony.lock").read_text())
    if (
        not modified <= paths | {"symfony.lock"} or
        checked("git", "ls-files", "--unmerged") or
        after.get(package, {}).get("recipe", {}).get("ref") != data["new_ref"] or
        {key: value for key, value in before.items() if key != package} !=
        {key: value for key, value in after.items() if key != package}
    ):
        raise RuntimeError(f"Unexpected changes or recipe reference for {package}; review the checkout")

    for path in modified:
        target = Path(path)

        if any(parent.is_symlink() for parent in (target, *target.parents)):
            raise RuntimeError(f"Recipe created a symlink: {path}")
        if target.is_file() and any(
            line.startswith(("<<<<<<< ", "=======", ">>>>>>> "))
            for line in target.read_text(errors="replace").splitlines()
        ):
            raise RuntimeError(f"Recipe left conflict markers in {path}")

    checked("git", "diff", "--check")
    checked("git", "diff", "--cached", "--check")


def composer_phar(directory):
    composer = shutil.which("composer")

    if composer is None:
        raise RuntimeError("Composer is not available")

    phar = Path(directory) / "composer.phar"
    phar.symlink_to(Path(composer).resolve())
    return phar


def current_recipe_state(package, baseline):
    if not NAME.fullmatch(package) or not REF.fullmatch(baseline):
        raise RuntimeError("Invalid recipe name or baseline reference")

    with tempfile.TemporaryDirectory(prefix="recipe-composer-") as directory:
        phar = composer_phar(directory)
        environment = dict(os.environ, COMPOSER_PHAR=str(phar), XDEBUG_MODE="off")
        result = run("php", "scripts/ci/inspect-recipe.php", package, env=environment, check=False)

    if result.returncode or result.stderr.strip():
        raise RuntimeError(f"Recipe verification failed for {package}:\n{result.stdout}\n{result.stderr}")

    data = json.loads(result.stdout)

    if data["name"] != package or data["old_ref"] != baseline or not REF.fullmatch(data["new_ref"]):
        raise RuntimeError(f"Unexpected recipe references for {package}")

    return "current" if data["new_ref"] == baseline else "outdated"


def check_current(package, baseline):
    if current_recipe_state(package, baseline) != "current":
        raise RuntimeError(f"Recipe {package} is not confirmed current on the base branch")


def format_file_rows(entries, stream, highlight_unmerged=False):
    prefix, reset = ("\033[34m", "\033[0m") if use_color(stream) else ("", "")
    status_width = max(len(status) for _, status, _ in entries)
    location_width = max(len(location) for _, _, location in entries)

    rows = []

    for path, status, location in sorted(entries):
        red = "\033[31m" if prefix and highlight_unmerged and status == "unmerged" else ""
        path_reset = reset if red else ""
        rows.append(f"  {prefix}{status.ljust(status_width)}{reset}  {location.ljust(location_width)}  {red}{path}{path_reset}")

    return "\n".join(rows)


def parse_status_rows(status):
    labels = {"M": "modified", "A": "added", "D": "deleted", "T": "type changed",
              "R": "renamed", "C": "copied", "U": "unmerged"}
    conflicts = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}
    entries = []

    for line in status.splitlines():
        if len(line) < 4 or line[2] != " ":
            raise RuntimeError(f"Unexpected Git status: {line!r}; review with git status")

        codes, path = line[:2], line[3:]

        if codes in conflicts:
            entries.append((path, "unmerged", codes))
            continue

        for code, location in zip(codes, ("staged", "unstaged")):
            if code != " ":
                entries.append((path, labels.get(code, f"status {code!r}"), location))

    return entries


def report_local_changes(expected):
    output = checked("git", "status", "--porcelain=v1", "--no-renames", "--untracked-files=no", "-z")
    statuses = {"M": "modified", "A": "added", "D": "deleted", "T": "type changed"}
    entries = []

    for item in output.split("\0"):
        if not item:
            continue
        if len(item) < 4 or item[2] != " " or any(code not in " MADT" for code in item[:2]):
            raise RuntimeError(f"Unexpected Git status while reporting changes: {item!r}")

        path = item[3:]

        for code, location in zip(item[:2], ("staged", "unstaged")):
            if code != " ":
                entries.append((path, statuses[code], location))

    if {path for path, _, _ in entries} != expected:
        raise RuntimeError("Git status changed while reporting recipe changes; review the checkout")

    entries = [(path if path.isprintable() else json.dumps(path), status, location)
               for path, status, location in entries]
    prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stdout) else ("", "")
    print(f"\n{prefix}Changed files:{reset}\n{format_file_rows(entries, sys.stdout)}")


def ensure_clean_tracked_tree():
    status = checked("git", "status", "--porcelain=v1", "--no-renames", "--untracked-files=no")

    if status:
        entries = parse_status_rows(status)

        if not entries:
            raise RuntimeError("Unexpected empty Git status; review with git status")

        prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stderr) else ("", "")
        files = format_file_rows(entries, sys.stderr)
        raise RuntimeError(
            "Tracked changes are present; the working tree and index must be clean.\n"
            f"\n{prefix}Changed files:{reset}\n{files}\n"
            f"\n{prefix}Review changes:{reset}\n  git status\n"
            "\nCommit tracked changes before updating a recipe."
        )


def update_local(package):
    if not NAME.fullmatch(package):
        raise RuntimeError("Specify a recipe as vendor/package")

    ensure_clean_tracked_tree()

    with tempfile.TemporaryDirectory(prefix="recipe-composer-") as directory:
        _, modified = update_one(package, composer_phar(directory), False)

    if modified:
        report_local_changes(modified)
        prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stdout) else ("", "")
        print(
            f"\n{prefix}Review changes:{reset}\n"
            "  git status\n"
            "  git diff --cached\n"
            "  git diff\n"
            f"\n{prefix}Suggested commit message (after review):{reset}\n"
            f"  Chore(deps): Update {package} recipe"
        )


def select_recipe():
    packages = discover()

    if not packages:
        print("No installed recipes have updates available.", flush=True)
        return None

    prefix, reset = ("\033[34m", "\033[0m") if use_color(sys.stdout) else ("", "")
    width = len(str(len(packages)))

    print("Available recipe updates:", flush=True)

    for index, package in enumerate(packages, 1):
        number = str(index)
        print(f"  {' ' * (width - len(number))}{prefix}[{number}]{reset} {package}", flush=True)

    print(f"  {' ' * (width - 1)}{prefix}[0]{reset} Cancel", flush=True)
    choices = f"1-{len(packages)}" if len(packages) > 1 else "1"

    while True:
        print(f"Select a recipe by number ({prefix}{choices}{reset}, {prefix}0{reset} to cancel):", flush=True)
        selection = sys.stdin.readline()

        if not selection:
            raise RuntimeError("No selection received; use RECIPE=vendor/package for non-interactive use")

        selection = selection.strip()

        if selection == "0":
            print("Recipe update cancelled.", flush=True)
            return None

        if selection.isascii() and selection.isdecimal() and 1 <= int(selection) <= len(packages):
            return packages[int(selection) - 1]

        print("Invalid selection; enter a listed number or 0 to cancel.", flush=True)


def prepare():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Recipe updates are restricted to the ephemeral GitHub Actions checkout")
    if changes():
        raise RuntimeError("Recipe update checkout is not clean")

    REPORT.mkdir(parents=True, exist_ok=True)
    packages = discover(include_missing=True)
    completed = []
    conflicts = []
    source = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="recipe-composer-") as directory:
        phar = composer_phar(directory)

        for package in packages:
            with tempfile.TemporaryDirectory(prefix="recipe-attempt-") as attempt:
                clone = Path(attempt) / "checkout"
                head = checked("git", "rev-parse", "HEAD").strip()
                checked("git", "clone", "--quiet", "--no-hardlinks", "--no-checkout", "--", str(source), str(clone))

                try:
                    os.chdir(clone)
                    checked("git", "checkout", "--quiet", "--detach", head)
                    (clone / "vendor").symlink_to(source / "vendor", target_is_directory=True)
                    exclude = clone / ".git" / "info" / "exclude"
                    exclude.parent.mkdir(parents=True, exist_ok=True)
                    previous = exclude.read_text() if exclude.exists() else ""
                    exclude.write_text(previous + "\n/vendor\n")

                    try:
                        installed = json.loads(Path("symfony.lock").read_text()).get(package, {}).get("recipe")
                        data, modified = (
                            update_one(package, phar, True) if installed is not None else install_one(package, phar)
                        )
                    except RecipeConflict as error:
                        conflicts.append({
                            "name": error.data["name"],
                            "old_ref": error.data["old_ref"],
                            "new_ref": error.data["new_ref"],
                            "files": error.files,
                        })
                        print(f"{package} has conflicts; continuing with other recipes.", flush=True)
                        continue

                    if not modified:
                        continue

                    checked("git", "add", "--all", "--", ".")
                    checked(
                        "git", "-c", "user.name=github-actions[bot]", "-c",
                        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                        "commit", "-m", f"Chore(deps): {'Update' if installed is not None else 'Install'} {package} recipe",
                        "-m", "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>",
                    )
                    commit = checked("git", "rev-parse", "HEAD").strip()
                finally:
                    os.chdir(source)

                checked("git", "fetch", "--no-tags", str(clone), commit)
                checked(
                    "git", "-c", "user.name=github-actions[bot]", "-c",
                    "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                    "cherry-pick", "FETCH_HEAD",
                )
                completed.append(data)

    (REPORT / "conflicts.json").write_text(json.dumps(conflicts, indent=2) + "\n")
    (REPORT / "outdated.json").write_text(json.dumps(packages, indent=2) + "\n")

    template = Path(".github/pull_request_template.md").read_text()
    summary = "\n".join(
        f"* `{item['name']}`: `{item['old_ref'] or 'not installed'}` → `{item['new_ref']}`" for item in completed
    )
    conflict_summary = ""

    if conflicts:
        conflict_summary = "\n\n**Conflicted recipes excluded from this PR:**\n"
        for item in conflicts:
            files = ", ".join(f"<code>{html.escape(path)}</code>" for path in item["files"])
            conflict_summary += f"\n* `{item['name']}`: {files or 'No unmerged paths reported; inspect the workflow run.'}"
        conflict_summary += "\n\nSeparate issues track these conflicts; resolve them outside this PR."

    template = template.replace(
        "* Describe the change\n* Explain why it is needed",
        f"Update or install Symfony Flex recipes. Review upstream changes and project customizations.\n\n{summary}"
        f"{conflict_summary}\n\n**Before merging:** Review upstream recipe changes and project customizations, "
        "then confirm normal PR CI passes. Normal PR CI has not yet run.",
    )
    (REPORT / "pr.md").write_text(template)
    (REPORT / "recipes.json").write_text(json.dumps(completed, indent=2) + "\n")


def main():
    try:
        if len(sys.argv) == 1:
            prepare()
        elif len(sys.argv) == 3 and sys.argv[1] == "--local":
            package = sys.argv[2]

            if not package:
                ensure_clean_tracked_tree()
                package = select_recipe()

            if package is not None:
                update_local(package)
        elif len(sys.argv) == 4 and sys.argv[1] == "--check-current":
            check_current(sys.argv[2], sys.argv[3])
        elif len(sys.argv) == 4 and sys.argv[1] == "--current-state":
            print(current_recipe_state(sys.argv[2], sys.argv[3]))
        else:
            raise RuntimeError(
                "Usage: recipe-updates.py [--local vendor/package | "
                "--check-current vendor/package ref | --current-state vendor/package ref]"
            )
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        if sys.argv[1:2] == ["--local"]:
            prefix, reset = ("\033[31m", "\033[0m") if use_color(sys.stderr) else ("", "")
            print(f"{prefix}[FAIL]{reset} {error}", file=sys.stderr)
        else:
            print(f"::error::{error}", file=sys.stderr)

        return 1

    return 0


def use_color(stream):
    color = os.environ.get("COLOR", "auto")
    return not os.environ.get("NO_COLOR") and (
        color == "always" or
        (color == "auto" and stream.isatty() and os.environ.get("TERM") != "dumb")
    )


if __name__ == "__main__":
    sys.exit(main())
