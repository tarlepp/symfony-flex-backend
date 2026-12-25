#!/usr/bin/env python3
"""Test Make help, information output, and report preparation offline."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make test-command-output
#     make test-make-information-output
#   To run only this suite from the repository root inside the container:
#     python3 scripts/make/tests/make-information-output-test.py
#
# Requirements:
#   Python 3, PHP, Bash, Make, Git, jq, and Linux pseudo-terminal support.
#
# Details:
#   Tests run copied Make recipes and helpers in a temporary project. Stubs
#   replace external tools and uploaders, while local formatters process
#   fixture data. The suite does not upload reports or query a live registry.
#
# Callers:
#   Makefile:
#     - `test-make-information-output` target.
#   Scripts:
#     - `scripts/tests/command-output-contract-test.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

import json
import os
from pathlib import Path
import pty
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]


def help_entries(output):
    """Reconstruct descriptions from aligned help continuation lines."""
    entries = {}
    name = None

    for line in re.sub(r"\x1b\[[0-9;]*m", "", output).splitlines():
        match = re.match(r"^    ([a-zA-Z0-9-]+) +(.*)$", line)

        if match:
            name = match.group(1)
            entries[name] = re.sub(r"(\[(?:DESTRUCTIVE|OVERWRITE|HOST)\]) +", r"\1 ", match.group(2))
        elif name and re.match(r"^ {5,}\S", line):
            entries[name] += " " + line.strip()
        else:
            name = None

    return entries


def make_source_text():
    """Expand target registrations and recipes at their Make parse locations."""
    makefile = ROOT / "Makefile"
    source = makefile.read_text()
    fragment_match = re.search(
        r"^TARGET_MAKEFILES := \\\n(.*?)^TARGET_FRAGMENT_PHASE :=",
        source,
        flags=re.M | re.S,
    )

    assert fragment_match is not None

    fragments = re.findall(r"scripts/make/targets/\S+", fragment_match.group(1))
    include = "include $(TARGET_MAKEFILES)"
    first_include = source.index(include)
    second_include = source.index(include, first_include + len(include))
    registrations = []
    recipes = []

    for fragment in fragments:
        content = (ROOT / fragment).read_text().rstrip("\n")
        _, _, content = content.partition("\n")
        registration, separator, recipe = content.partition("\nelse\n")

        assert separator

        recipe, separator, _ = recipe.rpartition("\nendif")

        assert separator

        registrations.append(registration)
        recipes.append(recipe)

    return (
        source[:first_include]
        + "\n".join(registrations)
        + source[first_include + len(include):second_include]
        + "\n".join(recipes)
        + source[second_include + len(include):]
    )


class InformationOutputTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="make-information-")

        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

        for directory in (
            "scripts/output", "scripts/make", "scripts/reports", "scripts/docker",
            "scripts/make/targets", "scripts/ci", "bin", "vendor/bin", "build/logs", "src", "tests",
            "public", "migrations",
        ):
            (self.root / directory).mkdir(parents=True)

        shutil.copyfile(ROOT / "Makefile", self.root / "Makefile")

        for path in (
            "output/command-output.sh", "output/command-progress.py",
            "output/native-output.sh", "output/native-output.py",
            "output/report-output.sh", "make/make.sh", "make/make-help.sh",
            "make/targets/information.mk", "make/targets/tests.mk", "make/targets/quality.mk",
            "make/targets/checks.mk",
            "make/targets/reports.mk", "make/targets/setup.mk",
            "make/targets/lifecycle.mk", "make/targets/docker.mk",
            "reports/prepare-sonar-reports.sh", "reports/project-stats.sh",
            "reports/project-stats.py", "reports/tool-versions.sh",
            "docker/docker-images.sh", "ci/ci-detect-changes.sh", "make/compose-context.sh",
        ):
            destination = self.root / "scripts" / path

            shutil.copyfile(ROOT / "scripts" / path, destination)
            destination.chmod(0o755)

        # Keep local parsing and formatting real while stubbing tool inventory
        # and report generation.
        fixture = """#!/usr/bin/env bash
printf '%s %s\\n' "$0" "$*" >> "$CALLS"
if [ "${CHECK_VERSION_XDEBUG:-0}" = 1 ]; then
    case "$(basename "$0")" in
        php|console|composer)
            if [ "${XDEBUG_MODE:-}" != off ]; then
                echo 'Xdebug: [Step Debug] unexpected connection attempt' >&2
                exit 8
            fi ;;
    esac
fi
if [ "${VERSION_DIAGNOSTICS:-0}" = 1 ]; then
    case "$(basename "$0")" in
        console)
            echo '[2099-01-01T00:00:00+00:00] deprecation.INFO: Unrelated package deprecated an API' >&2
            echo '[2099-02-02T00:00:00+00:00] deprecation.WARNING: Another deprecation' >&2
            echo '{"message":"Different deprecation","channel":"deprecation","level":200}' >&2
            echo '[2099-01-01T00:00:00+00:00] app.WARNING: Keep this warning' >&2 ;;
        composer)
            if [[ " $* " == *" --ansi "* ]]; then
                printf '\\033[32mPHP\\033[39m version \\033[33m9.9.9\\033[39m (/different/php)\\n' >&2
            fi
            echo '[2099-01-01T00:00:00+00:00] deprecation.INFO: Unrelated package deprecated an API' >&2
            echo '{"message":"Different deprecation","channel":"deprecation","level":200}' >&2
            echo 'PHP version 9.9.9 (/different/php)' >&2
            echo 'Run the "some-other-command" command to get more detailed diagnostics output.' >&2
            echo 'Composer warning: Keep this warning' >&2 ;;
    esac
fi
if [ "$(basename "$0")" = "${FAIL_COMMAND:-}" ]; then
    echo 'native failure diagnostic' >&2
    exit 7
fi
case "$(basename "$0")" in
    jq)
        if [[ "$*" == *dependencies* || "$*" == *--slurpfile* ]]; then exec /usr/bin/jq "$@"; fi
        printf '{"fixture": true}\\n' ;;
    python3)
        if [ "${1:-}" != --version ] && [[ "$*" != "-m pip "* ]]; then
            exec /usr/bin/python3 "$@"
        fi
        printf 'Python fixture version\\n' ;;
    composer)
        if [[ "$*" == *--format=json* ]]; then
            printf '{"dependencies":{"first":{"license":["MIT"]},"second":{"license":["MIT"]},"third":{"license":["MIT","Apache-2.0"]},"fourth":{"license":[]}}}\\n'
        else
            printf 'native Composer version\\n'
        fi ;;
    *) printf 'native information\\n' ;;
esac
if [[ "$*" == *php-coveralls* ]]; then
    printf '{}\\n' > build/logs/coveralls-upload.json
    printf 'Dump submitting json file: build/logs/coveralls-upload.json\\n'
    if [ "${UPLOAD_FAIL:-0}" = 1 ]; then
        echo 'Client error occurred. status: 422 Unprocessable Entity' >&2
        exit 1
    fi
    echo 'Finish submitting. status: 200 OK'
fi
if [[ "$*" == *--log-json=* ]]; then
    if [ "${OMIT_REPORTS:-0}" != 1 ]; then printf '{}\\n' > build/phploc.json; fi
    if [ "${PHPLOC_SAMPLE:-0}" = 1 ]; then
        printf 'Size\\n  Lines of Code (LOC)   42\\n  Comment Lines of Code  12 (28.57%%)\\n'
        printf 'Cyclomatic Complexity\\n  Average Complexity per Class  3.51\\nDependencies\\nStructure\\n'
    fi
fi
"""

        for name in ("bin/php", "bin/php-fpm", "bin/console", "bin/composer", "bin/jq",
                     "bin/python3", "bin/node", "bin/pnpm"):
            file = self.root / name

            file.write_text(fixture)
            file.chmod(0o755)

        docker = self.root / "bin/docker"

        docker.write_text("""#!/bin/sh
if [ "$1 $2 $3" = 'buildx imagetools inspect' ]; then
    if [ "${DOCKER_FAIL:-0}" = 1 ]; then
        echo 'fixture registry unavailable' >&2
        exit 7
    fi
    case "$*" in
        *--raw*) printf '{"mediaType":"application/vnd.oci.image.index.v1+json","manifests":[{"platform":{"os":"linux","architecture":"amd64"}},{"platform":{"os":"linux","architecture":"arm64"}}]}\\n' ;;
        *) printf 'sha256:fixture\\n' ;;
    esac
fi
if [ "$1 $2" = 'buildx inspect' ]; then
    printf 'Name: fixture\\nDriver: docker\\nPlatforms: linux/amd64, linux/arm64\\n'
fi
exit 0
""")
        docker.chmod(0o755)

        self.calls = self.root / "calls"

        (self.root / "vendor/composer").mkdir()
        (self.root / "composer.json").write_text(json.dumps({
            "require": {"example/runtime": "*"},
            "require-dev": {"phpunit/phpunit": "*"},
        }))
        (self.root / "vendor/composer/installed.json").write_text(json.dumps({
            "packages": [
                {"name": "example/runtime", "version": "2.3.4",
                 "description": "Runtime dependency introduction"},
                {"name": "symfony/framework-bundle", "version": "v8.1.11",
                 "description": "Symfony framework"},
                {"name": "phpunit/phpunit", "version": "13.4.6",
                 "description": "Development test framework"},
                {"name": "example/transitive", "version": "1.0.0",
                 "description": "Transitive dependency"},
            ]
        }))

        self.clover = self.root / "build/logs/clover.xml"
        self.junit = self.root / "build/logs/junit.xml"

        self.clover.write_text('<coverage><file name="/app/src/Example.php"/></coverage>\n')
        self.junit.write_text('<testsuites><testcase file="/app/tests/ExampleTest.php"/></testsuites>\n')
        (self.root / "src/Example.php").write_text("<?php\n")

    def make(self, target, *arguments, merged_output=False, **overrides):
        """Run the container-side launcher in the fixture with a fresh call log."""
        self.calls.write_text("")

        environment = dict(
            os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
            CALLS=str(self.calls), COLOR="never", NO_COLOR="", FAIL_COMMAND="", UPLOAD_FAIL="0",
            NVM_DIR=str(self.root / "missing-nvm"),
        )

        environment.pop("GITHUB_OUTPUT", None)

        if target == "project-stats":
            environment.pop("BASE_SHA", None)
            environment.pop("HEAD_SHA", None)

        environment.update(overrides)

        result = subprocess.run(
            ["bash", "scripts/make/make.sh", "APPLICATION_CONFIG=fixture.json",
             "INSIDE_DOCKER_CONTAINER=1", target, *arguments],
            cwd=self.root, env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if merged_output else subprocess.PIPE,
            text=True, check=False,
        )

        return result

    @staticmethod
    def unindent_make_output(output):
        """Remove the Make dispatch prefix while retaining native indentation."""
        return "".join(
            line[2:] if line.startswith("  ") else line
            for line in output.splitlines(keepends=True)
        )

    def init_stats_repository(self):
        """Track the sample source so statistics can discover it in Git's index."""
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, capture_output=True)
        subprocess.run(
            ["git", "add", "--", "src/Example.php"],
            cwd=self.root, check=True, capture_output=True,
        )

    def test_help_lists_every_documented_target_once_with_purpose_and_risk(self):
        (self.root / "help").touch()

        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "[RUN] Command help\n[OK] Command help\n")

        combined = self.make("help", merged_output=True)

        self.assertEqual(combined.returncode, 0, combined.stdout)
        self.assertTrue(combined.stdout.endswith("\n[OK] Command help\n"), combined.stdout)
        self.assertNotIn("\n\n[OK] Command help\n", combined.stdout)

        expected = re.findall(r"^([a-zA-Z0-9-]+):.*## ", make_source_text(), re.M)
        actual = re.findall(r"^    ([a-zA-Z0-9-]+) +", result.stdout, re.M)

        self.assertCountEqual(actual, expected)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertTrue(all(
            not line or line.startswith("  ")
            for line in result.stdout.splitlines()
        ), result.stdout)

        for title in (
            "Docker lifecycle", "Docker images", "Setup, dependencies", "Application tests",
            "Dependency, security", "Linting and static analysis", "Configuration and information",
            "Reports and uploads",
        ):
            self.assertIn(title, result.stdout)

        self.assertRegex(result.stdout, r"docker-prune +\[DESTRUCTIVE\]")
        self.assertRegex(result.stdout, r"generate-jwt-keys +\[OVERWRITE\]")
        self.assertNotIn("\033", result.stdout)

        help_lines = {
            match.group(1): line
            for line in result.stdout.splitlines()
            if (match := re.match(r"^    ([a-zA-Z0-9-]+) +(.*)$", line))
        }
        marker_positions = {
            help_lines[name].index("[OVERWRITE]")
            for name in (
                "docker-build-platform",
                "docker-build-pre-pr-development",
                "docker-build-pre-pr-production",
                "docker-image-update-pins",
            )
        }

        self.assertEqual(len(marker_positions), 1)

        result = self.make("help", COLOR="always")

        self.assertIn("\033[34m", result.stdout)
        self.assertIn("  \033[34mRun from the repository root.\033[0m", result.stdout)
        self.assertIn("  \033[34mFilter:\033[0m", result.stdout)
        self.assertIn("  \033[34mGroups:\033[0m", result.stdout)
        self.assertIn(
            "  \033[31m[DESTRUCTIVE]\033[0m deletes/stops resources; "
            "\033[33m[OVERWRITE]\033[0m replaces files or tags.",
            result.stdout,
        )

        destructive_entry = next(
            line for line in result.stdout.splitlines() if "docker-prune" in line
        )
        overwrite_entry = next(
            line for line in result.stdout.splitlines() if "generate-jwt-keys" in line
        )

        self.assertIn("\033[31m[DESTRUCTIVE]", destructive_entry)
        self.assertNotIn("\033[33m[DESTRUCTIVE]", destructive_entry)
        self.assertIn("\033[33m[OVERWRITE]", overwrite_entry)

        result = self.make("help", COLOR="always", NO_COLOR="1")

        self.assertNotIn("\033", result.stdout)

        result = self.make("help", "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(re.findall(r"^    ([a-zA-Z0-9-]+) +", result.stdout, re.M), expected)

    def test_change_preview_defaults_overrides_cleanup_and_failure(self):
        detector = self.root / "scripts/ci/ci-detect-changes.sh"

        detector.write_text(
            '#!/bin/bash\n'
            'printf "%s|%s|%s|%s|%s\\n" "$BASE_SHA" "$HEAD_SHA" "$EVENT_NAME" '
            '"$COLOR" "$GITHUB_OUTPUT"\n'
            '[ "$CI_JOB_PREVIEW_INDENT" = "  " ] || exit 9\n'
            'printf "php=true\\n" >> "$GITHUB_OUTPUT"\n'
            'exit "${DETECT_EXIT:-0}"\n'
        )

        for arguments, expected, exit_code in (
            ((), "HEAD^|HEAD|pull_request|never|", 0),
            (("BASE_SHA=master", "HEAD_SHA=topic", "EVENT_NAME=push", "COLOR=always"),
             "master|topic|push|always|", 0),
            (("COLOR=always", "NO_COLOR=1"), "HEAD^|HEAD|pull_request|never|", 0),
            ((), "HEAD^|HEAD|pull_request|never|", 7),
        ):
            with self.subTest(arguments=arguments, exit_code=exit_code):
                result = self.make(
                    "ci-detect-changes", *arguments, DETECT_EXIT=str(exit_code),
                )

                self.assertEqual(result.returncode == 0, exit_code == 0, result.stderr)

                stdout = self.unindent_make_output(result.stdout)

                self.assertTrue(stdout.startswith(expected), stdout)

                output = Path(stdout.strip().split("|")[-1])

                self.assertFalse(output.exists(), "Temporary output must be removed")

                if exit_code:
                    self.assertIn("[FAIL] Preview CI validation selection (exit 2)", result.stderr)

    def test_change_preview_preserves_caller_output(self):
        detector = self.root / "scripts/ci/ci-detect-changes.sh"

        detector.write_text(
            '#!/bin/bash\n'
            'printf "php=true\\n" >> "$GITHUB_OUTPUT"\n'
        )

        output = self.root / "caller-output"

        output.write_text("existing=true\n")

        result = self.make("ci-detect-changes", GITHUB_OUTPUT=str(output))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.read_text(), "existing=true\nphp=true\n")

    def test_change_preview_has_no_blank_line_before_outcome(self):
        detector = self.root / "scripts/ci/ci-detect-changes.sh"

        detector.write_text(
            '#!/bin/bash\n'
            'printf "Core CI jobs\\n  External reporting requires tokens.\\n\\n"\n'
            'exit "${DETECT_EXIT:-0}"\n'
        )

        for grouped, target, color, exit_code in (
            ("0", "", "never", 0),
            ("1", "ci-detect-changes", "never", 0),
            ("0", "ci-detect-changes", "always", 0),
            ("0", "ci-detect-changes", "never", 7),
        ):
            with self.subTest(grouped=grouped, target=target, color=color, exit_code=exit_code):
                result = self.make(
                    "ci-detect-changes", merged_output=True,
                    OUTPUT_RUN_GROUPED=grouped, OUTPUT_RUN_TARGET=target,
                    OUTPUT_RUN_GROUPED_STARTED="0", COLOR=color, DETECT_EXIT=str(exit_code),
                )

                self.assertEqual(result.returncode == 0, exit_code == 0, result.stdout)

                output = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
                label = "Preview CI validation selection"

                if target:
                    label += " (make ci-detect-changes)"

                outcome = f"[FAIL] {label} (exit 2)" if exit_code else f"[OK] {label}"

                self.assertIn(
                    "  Core CI jobs\n    External reporting requires tokens.\n" + outcome + "\n",
                    output,
                )
                self.assertIn(f"[RUN] {label}\n", output)

    def test_info_displays_message_without_executing_it(self):
        for color, no_color, prefix in (
            ("always", "", "\033[34m[INFO]\033[0m"),
            ("never", "", "[INFO]"),
            ("always", "1", "[INFO]"),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = self.make("info", "info_msg=exit 7", COLOR=color, NO_COLOR=no_color)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertIn(f"{prefix} exit 7\n", result.stderr)
                self.assertRegex(result.stderr, r"\n(?:\x1b\[32m)?\[OK\]")
                self.assertEqual(self.calls.read_text(), "")

        message = """Say "hello"; `exit 7`; 'single quotes' *"""

        result = self.make("info", f"info_msg={message}")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"[INFO] {message}\n", result.stderr)

    def test_configuration_lint_uses_shared_statuses_and_real_php(self):
        php = self.root / "bin/php"

        php.unlink()

        php_binary = shutil.which("php")

        assert php_binary is not None, "php is required for this test"

        php.symlink_to(php_binary)

        configuration = self.root / "fixture.json"

        for content, status in (('{"valid":true}', 0), ("{broken", 1), (None, 1)):
            for color, no_color, enabled in (
                ("always", "", True), ("never", "", False), ("always", "1", False),
            ):
                with self.subTest(content=content, color=color, no_color=no_color):
                    if content is None:
                        configuration.unlink(missing_ok=True)
                    else:
                        configuration.write_text(content)

                    result = self.make("lint-configuration", COLOR=color, NO_COLOR=no_color)

                    self.assertEqual(result.returncode, 0 if status == 0 else 2, result.stderr)

                    label = "INFO" if status == 0 else "FAIL"
                    code = 34 if status == 0 else 31
                    prefix = f"\033[{code}m[{label}]\033[0m" if enabled else f"[{label}]"

                    self.assertIn(prefix, result.stderr)

                    if status:
                        self.assertIn("[FAIL]", result.stderr)
                        self.assertNotIn("[OK]", result.stderr)
                        self.assertNotIn("[INFO]", result.stderr)
                    else:
                        self.assertIn("[OK]", result.stderr)

                    self.assertNotRegex(result.stderr, r"make(?:\[[0-9]+\])?: \*\*\*")

    def test_metadata_drives_help_routing_and_completion_labels(self):
        quality_makefile = self.root / "scripts/make/targets/quality.mk"
        quality_original = quality_makefile.read_text()
        registration = (
            "$(call REGISTER_TARGET,phpcs,quality,wrapped,,Check PHP coding standards)"
        )
        quality_makefile.write_text(quality_original.replace(
            registration,
            "$(call REGISTER_TARGET,phpcs,reports,wrapped,OVERWRITE)",
        ))

        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout.split("Reports and uploads [GROUP=reports]\n", 1)[1],
                         r"phpcs +\[OVERWRITE\]")

        information_makefile = self.root / "scripts/make/targets/information.mk"
        information_original = information_makefile.read_text()
        registration = "$(call REGISTER_TARGET,configuration,information,wrapped,,Read application configuration)"

        information_makefile.write_text(information_original.replace(
            registration,
            "$(call REGISTER_TARGET,configuration,information,wrapped,,Custom label)",
        ))

        result = self.make("configuration")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[RUN] Custom label", result.stderr)
        self.assertIn("[OK] Custom label", result.stderr)
        self.assertNotIn("Read application configuration", result.stderr)

        information_makefile.write_text(information_original.replace(
            registration,
            "$(call REGISTER_TARGET,configuration,information,direct)",
        ))

        result = self.make("configuration")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("[RUN]", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

        information_makefile.write_text(information_original.replace(
            registration,
            "$(call REGISTER_TARGET,configuration,information,host)",
        ))

        result = self.make("configuration", "INSIDE_DOCKER_CONTAINER=0")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"fixture": True})
        self.assertNotIn("compose-context", result.stderr)

    def test_help_orders_groups_and_risk_levels_for_routine_use(self):
        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)

        titles = (
            "Docker lifecycle and interactive sessions [GROUP=lifecycle]",
            "Setup, dependencies and application maintenance [GROUP=setup]",
            "Configuration and information [GROUP=information]",
            "Application tests and tooling regressions [GROUP=tests]",
            "Linting and static analysis [GROUP=quality]",
            "Dependency, security and license checks [GROUP=checks]",
            "Reports and uploads [GROUP=reports]",
            "Docker images and host maintenance [GROUP=docker]",
        )
        positions = [result.stdout.index(title + "\n") for title in titles]

        self.assertEqual(positions, sorted(positions))

        for index, title in enumerate(titles):
            section = result.stdout.split(title + "\n", 1)[1]

            if index + 1 < len(titles):
                section = section.split(titles[index + 1] + "\n", 1)[0]

            entries = re.findall(r"^    ([a-zA-Z0-9-]+) +(.*)$", section, re.M)
            keys = [2 if description.startswith("[DESTRUCTIVE]") else
                    1 if description.startswith("[OVERWRITE]") else 0
                    for _, description in entries]

            self.assertEqual(keys, sorted(keys), title)

        self.assertIn(
            "Groups: lifecycle, setup, information, tests, quality, checks, reports, docker",
            result.stdout,
        )
        self.assertIn("make help GROUP=<group>", result.stdout)

    def test_help_group_headings_identify_filters_in_color_and_plain_output(self):
        headings = {
            "lifecycle": "Docker lifecycle and interactive sessions",
            "setup": "Setup, dependencies and application maintenance",
            "information": "Configuration and information",
            "tests": "Application tests and tooling regressions",
            "quality": "Linting and static analysis",
            "checks": "Dependency, security and license checks",
            "reports": "Reports and uploads",
            "docker": "Docker images and host maintenance",
        }

        for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
            with self.subTest(group="all", color=color, no_color=no_color):
                result = self.make("help", COLOR=color, NO_COLOR=no_color, merged_output=True)

                self.assertEqual(result.returncode, 0, result.stdout)

                for group, title in headings.items():
                    heading = f"{title} [GROUP={group}]"

                    if color == "always" and not no_color:
                        heading = f"\033[34m{heading}\033[0m"

                    self.assertIn(f"\n  {heading}\n    ", result.stdout)

                if no_color or color == "never":
                    self.assertNotIn("\033", result.stdout)

        for group, title in headings.items():
            for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
                with self.subTest(group=group, color=color, no_color=no_color):
                    result = self.make(
                        "help", f"GROUP={group}", COLOR=color, NO_COLOR=no_color, merged_output=True,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout)

                    heading = f"{title} [GROUP={group}]"

                    if color == "always" and not no_color:
                        heading = f"\033[34m{heading}\033[0m"

                    self.assertIn(f"\n  {heading}\n    ", result.stdout)
                    self.assertNotIn("\n  Destructive commands", result.stdout)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)

                    self.assertTrue(plain.endswith("\n[OK] Command help\n"))

                    if no_color or color == "never":
                        self.assertNotIn("\033", result.stdout)

    def test_help_wraps_descriptions_without_changing_completion(self):
        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        expected = dict(line.split("\t", 1) for line in completion.stdout.splitlines())

        for group in ("all", "lifecycle", "setup", "information", "tests",
                      "quality", "checks", "reports", "docker"):
            for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
                with self.subTest(group=group, color=color, no_color=no_color):
                    result = self.make(
                        "help", f"GROUP={group}", COLOR=color, NO_COLOR=no_color, merged_output=True,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
                    entries = help_entries(plain)

                    self.assertTrue(entries)

                    for name, description in entries.items():
                        self.assertEqual(description, expected[name], name)

                    positions = set()
                    description_column = None

                    for line in plain.splitlines():
                        if re.match(r"^  \S", line):
                            if positions:
                                self.assertEqual(len(positions), 1, (group, positions))

                            positions = set()
                            description_column = None

                        match = re.match(
                            r"^    ([a-zA-Z0-9-]+) +(?:(?:\[(?:DESTRUCTIVE|OVERWRITE|HOST)\]) +)*(\S.*)$",
                            line,
                        )

                        if match:
                            description_column = match.start(2)
                            positions.add(description_column)
                        elif description_column is not None and re.match(r"^ {5,}\S", line):
                            self.assertEqual(len(line) - len(line.lstrip()), description_column, line)

                    if positions:
                        self.assertEqual(len(positions), 1, (group, positions))

                    if group == "all":
                        self.assertEqual(entries, expected)
                        self.assertIn(
                            "    docker-prune                        [DESTRUCTIVE] [HOST] Kill running containers across the host\n"
                            "                                                             and prune unused Docker resources,\n",
                            plain,
                        )

                    self.assertTrue(all(len(line) <= 100 for line in plain.splitlines()), plain)
                    self.assertTrue(plain.endswith("\n[OK] Command help\n"))

        grouped = self.make("help", "GROUP=docker", OUTPUT_RUN_GROUPED="1", merged_output=True)
        direct = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "docker"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        self.assertEqual(grouped.returncode, 0, grouped.stdout)
        self.assertEqual(help_entries(grouped.stdout), help_entries(direct.stdout))
        self.assertEqual(direct.stderr, "")

        makefile = self.root / "scripts/make/targets/reports.mk"
        original = "Generate a PHPLOC JSON report"
        baseline = self.make("help", "GROUP=reports")
        line = next(line for line in baseline.stdout.splitlines() if "phploc " in line)
        prefix = line.index(original)
        exact = "x" * (100 - prefix)
        original_makefile = makefile.read_text()

        makefile.write_text(original_makefile.replace(original, f"{exact} next"))

        result = self.make("help", "GROUP=reports")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"{exact}\n{' ' * prefix}next\n", result.stdout)

        long_word = "x" * 120

        makefile.write_text(original_makefile.replace(original, f"Report {long_word} finished"))

        result = self.make("help", "GROUP=reports")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(help_entries(result.stdout)["phploc"], f"[OVERWRITE] Report {long_word} finished")
        self.assertIn(long_word, result.stdout)

    def test_full_help_uses_each_groups_name_width(self):
        for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
            with self.subTest(color=color, no_color=no_color):
                full = self.make("help", COLOR=color, NO_COLOR=no_color, merged_output=True)

                self.assertEqual(full.returncode, 0, full.stdout)

                full_plain = re.sub(r"\x1b\[[0-9;]*m", "", full.stdout)
                sections = re.split(r"(?m)^  .* \[GROUP=([a-z]+)\]\n", full_plain)
                by_group = dict(zip(sections[1::2], sections[2::2], strict=True))

                self.assertIn(
                    "    bash         [HOST]               Get bash inside PHP container\n",
                    by_group["lifecycle"],
                )
                self.assertIn(
                    "    docker-prune                        [DESTRUCTIVE] [HOST] Kill running containers across the host\n",
                    by_group["docker"],
                )

                for group, section in by_group.items():
                    filtered = self.make(
                        "help", f"GROUP={group}", COLOR=color, NO_COLOR=no_color, merged_output=True,
                    )

                    self.assertEqual(filtered.returncode, 0, filtered.stdout)

                    filtered_plain = re.sub(r"\x1b\[[0-9;]*m", "", filtered.stdout)
                    filtered_section = re.split(r"(?m)^  .* \[GROUP=[a-z]+\]\n", filtered_plain)[1]

                    self.assertEqual(section.rstrip().removesuffix("[OK] Command help").rstrip(),
                                     filtered_section.rstrip().removesuffix("[OK] Command help").rstrip())

    def test_compact_help_preserves_inventory_and_wraps_at_80_columns(self):
        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR="", HELP_COMPACT="1"),
            capture_output=True, text=True, check=True,
        )

        expected = dict(line.split("\t", 1) for line in completion.stdout.splitlines())

        for group in ("all", "lifecycle", "setup", "information", "tests",
                      "quality", "checks", "reports", "docker"):
            default = self.make("help", f"GROUP={group}", "HELP_COMPACT=0")

            self.assertEqual(default.returncode, 0, default.stderr)

            default_entries = help_entries(default.stdout)

            for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
                with self.subTest(group=group, color=color, no_color=no_color):
                    result = self.make(
                        "help", f"GROUP={group}", "HELP_COMPACT=1",
                        COLOR=color, NO_COLOR=no_color, merged_output=True,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
                    entries = {}
                    name = None

                    for line in plain.splitlines():
                        match = re.fullmatch(r"    ([a-zA-Z0-9-]+)((?: \[(?:DESTRUCTIVE|OVERWRITE|HOST)\])*)", line)

                        if match:
                            name = match.group(1)

                            self.assertNotIn(name, entries)

                            entries[name] = match.group(2).strip()
                        elif name and line.startswith("      "):
                            entries[name] = (entries[name] + " " + line.strip()).strip()
                        else:
                            name = None

                    self.assertTrue(entries)
                    self.assertEqual(entries, default_entries)

                    for name, description in entries.items():
                        self.assertEqual(description, expected[name], name)

                    if group == "all":
                        self.assertEqual(entries, expected)
                        self.assertIn(
                            "    docker-prune [DESTRUCTIVE] [HOST]\n"
                            "      Kill running containers across the host and prune unused Docker resources,\n",
                            plain,
                        )

                    self.assertTrue(all(len(line) <= 80 for line in plain.splitlines()), plain)
                    self.assertTrue(plain.endswith("\n[OK] Command help\n"))

                    if color == "always" and not no_color:
                        self.assertIn("\033[31m[DESTRUCTIVE]\033[0m", result.stdout)
                        if group == "docker":
                            self.assertIn(
                                "\033[31m[DESTRUCTIVE]\033[0m \033[34m[HOST]\033[0m",
                                result.stdout,
                            )
                    else:
                        self.assertNotIn("\033", result.stdout)

        direct = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "docker"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR="", HELP_COMPACT="1"),
            capture_output=True, text=True, check=True,
        )
        grouped = self.make("help", "GROUP=docker", "HELP_COMPACT=1", OUTPUT_RUN_GROUPED="1")

        self.assertEqual(grouped.returncode, 0, grouped.stderr)
        self.assertEqual(grouped.stdout, direct.stdout.rstrip("\n") + "\n")
        self.assertEqual(direct.stderr, "")

        invalid = self.make("help", "HELP_COMPACT=invalid")

        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("HELP_COMPACT must be 0 or 1", invalid.stderr)

        makefile = self.root / "scripts/make/targets/reports.mk"
        original = "Generate a PHPLOC JSON report"

        makefile.write_text(makefile.read_text().replace(original, "Report " + "x" * 120 + " finished"))

        result = self.make("help", "GROUP=reports", "HELP_COMPACT=1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("      " + "x" * 120 + "\n", result.stdout)

    def test_full_help_groups_destructive_commands_and_preserves_host_context(self):
        registrations = re.findall(
            r"^\$\(call REGISTER_TARGET,([^,]+),([^,]+),([^,]+),DESTRUCTIVE(?:,|\))",
            make_source_text(), re.M,
        )

        for compact in ("0", "1"):
            for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
                with self.subTest(compact=compact, color=color, no_color=no_color):
                    result = self.make(
                        "help", f"HELP_COMPACT={compact}", COLOR=color, NO_COLOR=no_color, merged_output=True,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)

                    self.assertNotIn("  Destructive commands\n", plain)

                    sections = re.split(r"(?m)^  .* \[GROUP=([a-z]+)\]\n", plain)
                    by_group = dict(zip(sections[1::2], sections[2::2], strict=True))

                    for name, group, execution in registrations:
                        section = by_group[group]
                        matches = re.findall(rf"(?m)^    {name} +\[DESTRUCTIVE\]([^\n]*)", section)

                        self.assertEqual(len(matches), 1, name)
                        self.assertEqual(matches[0].lstrip().startswith("[HOST]"), execution == "host", name)

                    self.assertTrue(plain.endswith("\n[OK] Command help\n"))
                    self.assertNotIn("\n\n[OK] Command help\n", plain)

                    if color == "always" and not no_color:
                        for name, _, execution in registrations:
                            line = next(
                                line for line in result.stdout.splitlines()
                                if f"\033[32m{name}" in line
                            )

                            self.assertIn("\033[31m[DESTRUCTIVE]", line)

                            if execution == "host":
                                self.assertIn("\033[34m[HOST]\033[0m", line)
                    else:
                        self.assertNotIn("\033", result.stdout)

        for group, target in (("lifecycle", "stop"), ("setup", "cache-clear"), ("docker", "docker-prune")):
            with self.subTest(group=group):
                result = self.make("help", f"GROUP={group}")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("  Destructive commands\n", result.stdout)
                self.assertRegex(result.stdout, rf"(?m)^    {target} +\[DESTRUCTIVE\] ")

    def test_docker_cleanup_help_describes_host_scope_and_volume_risk(self):
        descriptions = {
            "docker-kill-containers": "Kill running Docker containers across the host, including other projects",
            "docker-prune": "Kill running containers across the host and prune unused Docker resources, "
                            "including eligible volumes (data loss)",
            "docker-remove-containers": "Remove Docker containers across the host, including other projects",
            "docker-remove-images": "Remove Docker images across the host, including other projects",
        }

        for arguments in ((), ("GROUP=docker",)):
            with self.subTest(arguments=arguments):
                result = self.make("help", *arguments)

                self.assertEqual(result.returncode, 0, result.stderr)

                for name, description in descriptions.items():
                    self.assertEqual(help_entries(result.stdout)[name], f"[DESTRUCTIVE] [HOST] {description}")

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t[DESTRUCTIVE] [HOST] {description}\n", completion.stdout)

    def test_lifecycle_help_describes_logs_and_stop_effects(self):
        descriptions = {
            "logs": "[HOST] Follow PHP, nginx and MariaDB container logs",
            "ci-stop": "[DESTRUCTIVE] [HOST] Stop and remove CI containers and networks; retain named volumes",
            "stop": "[DESTRUCTIVE] [HOST] Stop and remove application containers and networks; retain named volumes",
        }

        for arguments in ((), ("GROUP=lifecycle",)):
            with self.subTest(arguments=arguments):
                result = self.make("help", *arguments)

                self.assertEqual(result.returncode, 0, result.stderr)

                for name, description in descriptions.items():
                    self.assertEqual(help_entries(result.stdout)[name], description)

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t{description}\n", completion.stdout)

    def test_startup_help_describes_initialization_effects(self):
        descriptions = {
            "daemon": "Start development in background; may install dependencies, replace JWT keys and run migrations",
            "daemon-build": "Build and start development in background; may install dependencies, "
                            "replace JWT keys and run migrations",
            "daemon-prod": "Build and start local production in background; may replace JWT keys and run migrations",
            "start": "Start and attach to development; may install dependencies, replace JWT keys and run migrations",
            "start-build": "Build, start and attach to development; may install dependencies, "
                           "replace JWT keys and run migrations",
            "start-prod": "Build, start and attach to local production; may replace JWT keys and run migrations",
            "ci-start": "Build and start the Compose PHP development service for CI",
        }

        for arguments in ((), ("GROUP=lifecycle",)):
            for compact in ("0", "1"):
                with self.subTest(arguments=arguments, compact=compact):
                    result = self.make("help", *arguments, f"HELP_COMPACT={compact}")

                    self.assertEqual(result.returncode, 0, result.stderr)

                    for name, description in descriptions.items():
                        if compact == "1":
                            match = re.search(
                                rf"(?m)^    {name} \[HOST\]\n((?:      .+\n)+)",
                                result.stdout,
                            )

                            self.assertIsNotNone(match)
                            assert match is not None

                            self.assertEqual(" ".join(line.strip() for line in match.group(1).splitlines()), description)
                        else:
                            self.assertEqual(help_entries(result.stdout)[name], f"[HOST] {description}")

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t[HOST] {description}\n", completion.stdout)

    def test_setup_help_describes_restrictions_and_overwrites(self):
        descriptions = {
            "configure-ci": "Configure application and JWT keys (GitHub Actions only)",
            "local-configuration": "Overwrite .env.local and secrets/application.local.json from templates",
        }

        for arguments in ((), ("GROUP=setup",)):
            for compact in ("0", "1"):
                with self.subTest(arguments=arguments, compact=compact):
                    result = self.make("help", *arguments, f"HELP_COMPACT={compact}")

                    self.assertEqual(result.returncode, 0, result.stderr)

                    for name, description in descriptions.items():
                        if compact == "1":
                            self.assertIn(f"    {name} [OVERWRITE]\n      {description}\n", result.stdout)
                        else:
                            self.assertEqual(help_entries(result.stdout)[name], f"[OVERWRITE] {description}")

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t[OVERWRITE] {description}\n", completion.stdout)

    def test_phpstan_help_describes_cache_clearing(self):
        descriptions = {
            "phpstan": "Analyze PHP code with PHPStan; clear application cache",
            "phpstan-github": "Analyze PHP with PHPStan using GitHub output; clear application cache",
        }

        for arguments in ((), ("GROUP=quality",)):
            for compact in ("0", "1"):
                with self.subTest(arguments=arguments, compact=compact):
                    result = self.make("help", *arguments, f"HELP_COMPACT={compact}")

                    self.assertEqual(result.returncode, 0, result.stderr)

                    for name, description in descriptions.items():
                        if compact == "1":
                            self.assertIn(f"    {name} [DESTRUCTIVE]\n      {description}\n", result.stdout)
                        else:
                            self.assertEqual(help_entries(result.stdout)[name], f"[DESTRUCTIVE] {description}")

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t[DESTRUCTIVE] {description}\n", completion.stdout)

    def test_help_and_completion_mark_every_host_target(self):
        registrations = re.findall(
            r"^\$\(call REGISTER_TARGET,([^,]+),([^,]+),([^,)]+)",
            make_source_text(), re.M,
        )

        visible = {name: (group, execution) for name, group, execution in registrations if group != "hidden"}

        for group in ("all", "lifecycle", "setup", "information", "tests",
                      "quality", "checks", "reports", "docker"):
            for color, no_color in (("never", ""), ("always", ""), ("always", "1")):
                with self.subTest(group=group, color=color, no_color=no_color):
                    result = self.make("help", f"GROUP={group}", COLOR=color, NO_COLOR=no_color)

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stderr.count("[RUN]"), 1)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)

                    self.assertIn(
                        "  Run from the repository root.\n"
                        "  On the Docker host, non-[HOST] commands are forwarded to the PHP container.\n"
                        "  Inside the PHP container, non-[HOST] commands run directly.\n",
                        plain,
                    )
                    self.assertIn("  Use Make targets as the entry point for supported user commands.\n", plain)
                    self.assertIn("  [HOST] marks commands that must run on the Docker host.\n", plain)

                    entries = {
                        match.group(1): match.group(2)
                        for line in plain.splitlines()
                        if (match := re.match(r"^    ([a-zA-Z0-9-]+) +(.*)$", line))
                    }
                    expected = {name for name, (category, _) in visible.items()
                                if group == "all" or category == group}

                    self.assertEqual(set(entries), expected)

                    for name, description in entries.items():
                        self.assertEqual("[HOST] " in description, visible[name][1] == "host", name)

                    if color == "always" and not no_color:
                        colored_entries = [line for line in result.stdout.splitlines()
                                           if "[HOST]" in line and line.startswith("    ")]

                        self.assertEqual(len(colored_entries), sum(
                            visible[name][1] == "host" for name in entries
                        ))

                        for line in colored_entries:
                            self.assertIn("\033[34m[HOST]\033[0m ", line)
                    else:
                        self.assertNotIn("\033", result.stdout)

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        entries = dict(line.split("\t", 1) for line in completion.stdout.splitlines())

        self.assertEqual(set(entries), set(visible))

        for name, description in entries.items():
            self.assertEqual("[HOST] " in description, visible[name][1] == "host", name)

    def test_full_help_omits_empty_sections(self):
        for target in (self.root / "scripts/make/targets").glob("*.mk"):
            target.write_text(target.read_text().replace(",DESTRUCTIVE", ","))

        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("  Destructive commands\n", result.stdout)

        target = self.root / "scripts/make/targets/information.mk"

        target.write_text(target.read_text().replace(",information,wrapped", ",information,wrapped,DESTRUCTIVE"))

        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("  Configuration and information [GROUP=information]\n", result.stdout)
        self.assertNotIn("  Destructive commands\n", result.stdout)

    def test_help_uses_registration_order_within_risk_levels(self):
        for group, expected in (
            ("reports", (
                "validate-junit-report", "verify-test-reports", "test-report-summary",
                "report-coveralls", "phploc", "phpmetrics", "prepare-sonar-reports",
            )),
            ("tests", (
                "test-command-output", "test-docker-images", "test-make-routing",
                "test-workflow-tool-updates",
                "test-command-output-core", "test-make-launcher", "test-make-check-output",
                "test-make-quality-output", "test-make-lifecycle-output",
                "test-make-information-output", "test-pre-pr-checks",
                "test-check-outcomes", "test-workflow-output", "test-composer-updates",
                "test-composite-action-shell",
                "test-ci-gates", "test-analyzer-workflow", "test-composer-cache",
                "test-ci-workflow-steps", "test-standalone-workflow-steps",
                "test-docker-image-workflow", "test-cve-remediation",
                "run-tests", "run-tests-php", "run-tests-phpdbg", "infection",
            )),
            ("quality", (
                "check-requirements", "check-skills", "composer-require-checker", "composer-unused",
                "composer-validate", "lint-configuration", "lint-markdown", "lint-python",
                "typecheck-python", "lint-workflows", "lint-composite-action-shell",
                "lint-compose", "check-composer-cache",
                "lint-yaml", "phplint", "php-parallel-lint",
                "ecs", "phpcs", "phpinsights", "composer-normalize", "ecs-fix",
                "phpstan", "phpstan-github", "psalm", "psalm-github", "psalm-shepherd",
            )),
            ("docker", (
                "docker-builder-platforms", "docker-image-check-updates",
                "docker-image-check-updates-advisory", "docker-check-php-minor",
                "docker-image-digest", "docker-image-verify-pins", "docker-setup-qemu",
                "docker-build-multi-platform", "docker-build-platform",
                "docker-build-pre-pr-development", "docker-build-pre-pr-production",
                "docker-image-update-pins", "docker-kill-containers", "docker-prune",
                "docker-remove-containers", "docker-remove-images",
            )),
        ):
            with self.subTest(group=group):
                result = self.make("help", f"GROUP={group}")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    re.findall(r"^    ([a-zA-Z0-9-]+) +", result.stdout, re.M),
                    list(expected),
                )

                if group == "quality":
                    full = self.make("help")

                    self.assertEqual(full.returncode, 0, full.stderr)

                    section = full.stdout.split("Linting and static analysis [GROUP=quality]\n", 1)[1]
                    section = section.split("\n  Dependency, security and license checks", 1)[0]

                    self.assertEqual(
                        re.findall(r"^    ([a-zA-Z0-9-]+) +", section, re.M),
                        list(expected),
                    )

        makefile = self.root / "scripts/make/targets/quality.mk"
        original = makefile.read_text()
        phpcs = "$(call REGISTER_TARGET,phpcs,quality,wrapped,,Check PHP coding standards)"
        phplint = "$(call REGISTER_TARGET,phplint,quality,wrapped,,Lint PHP files)"

        makefile.write_text(
            original.replace(phpcs, "TEMP_REGISTRATION").replace(phplint, phpcs)
            .replace("TEMP_REGISTRATION", phplint)
        )

        result = self.make("help", "GROUP=quality")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(result.stdout.index("    phpcs "), result.stdout.index("    phplint "))

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        targets = [line.split("\t", 1)[0] for line in completion.stdout.splitlines()]

        self.assertEqual(targets, sorted(targets))

    def test_help_inventory_matches_makefile_registrations_and_recipes(self):
        result = self.make("help")

        self.assertEqual(result.returncode, 0, result.stderr)

        listed = re.findall(r"^    ([a-zA-Z0-9-]+) +", result.stdout, re.M)
        makefile = make_source_text()
        registered = re.findall(r"^\$\(call REGISTER_TARGET,([^,]+),", makefile, re.M)
        recipes = re.findall(r"^([a-zA-Z0-9-]+):(?:.*## .*|)\n", makefile, re.M)

        self.assertCountEqual(registered, ["help", "info", *listed])
        self.assertEqual(recipes, registered)

        titles = (
            "Docker lifecycle and interactive sessions (host)",
            "Setup, dependencies and application maintenance",
            "Configuration and information", "Application tests and tooling regressions",
            "Linting and static analysis", "Dependency, security and license checks",
            "Reports and uploads",
            "Docker images and host maintenance (host)",
        )

        for title in titles:
            self.assertEqual(makefile.count(f"# {title}\n"), 2, title)

    def test_help_filters_each_group_and_rejects_invalid_selection(self):
        registrations = re.findall(
            r"^\$\(call REGISTER_TARGET,([^,]+),([^,]+),",
            make_source_text(), re.M,
        )

        for group in ("information", "tests", "quality", "checks", "reports",
                      "setup", "lifecycle", "docker"):
            with self.subTest(group=group):
                result = self.make("help", f"GROUP={group}", "INSIDE_DOCKER_CONTAINER=0")

                self.assertEqual(result.returncode, 0, result.stderr)

                actual = re.findall(r"^    ([a-zA-Z0-9-]+) +", result.stdout, re.M)

                self.assertCountEqual(actual, [name for name, category in registrations
                                              if category == group])
                self.assertEqual(self.calls.read_text(), "")

        default = self.make("help")
        explicit = self.make("help", "GROUP=all")

        self.assertEqual(default.stdout, explicit.stdout)

        result = self.make("help", "GROUP=invalid")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("  [FAIL] Unknown help group: invalid", result.stderr)
        self.assertIn(
            "  [INFO] Use GROUP=all|information|tests|quality|checks|reports|setup|lifecycle|docker",
            result.stderr,
        )
        self.assertIn("GROUP=all|information", result.stderr)
        self.assertIn("[FAIL] Command help (exit 64)", result.stderr)
        self.assertNotIn("Available commands", result.stdout)
        self.assertNotIn("[OK]", result.stderr)

        result = self.make("help", "GROUP=quality", "-n")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Available commands", result.stdout)
        self.assertEqual(self.calls.read_text(), "")

    def test_help_and_completion_describe_test_variants(self):
        result = self.make("help", "GROUP=tests")

        self.assertEqual(result.returncode, 0, result.stderr)

        for description in (
            "Run Infection mutation tests",
            "Run PHPUnit tests with phpdbg if available",
            "Run PHPUnit tests with PHP",
            "Run PHPUnit tests with phpdbg",
            "Test Docker helpers offline with mocks (live pins: docker-image-verify-pins)",
        ):
            self.assertIn(description, " ".join(help_entries(result.stdout).values()))

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )
        self.assertIn(
            "test-docker-images\tTest Docker helpers offline with mocks "
            "(live pins: docker-image-verify-pins)\n",
            completion.stdout,
        )

    def test_test_and_report_risk_markers_in_help_and_completion(self):
        test_targets = ("run-tests", "run-tests-php", "run-tests-phpdbg")
        report_targets = ("phploc", "phpmetrics")

        for group, names, risk in (
            ("tests", test_targets, "DESTRUCTIVE"),
            ("reports", report_targets, "OVERWRITE"),
        ):
            for arguments in ((), (f"GROUP={group}",)):
                with self.subTest(group=group, arguments=arguments):
                    result = self.make("help", *arguments)

                    self.assertEqual(result.returncode, 0, result.stderr)

                    for name in names:
                        self.assertRegex(result.stdout, rf"(?m)^    {name} +\[{risk}\] ")

                    if group == "tests":
                        for name in names:
                            self.assertRegex(help_entries(result.stdout)[name], r"^\[DESTRUCTIVE\] .*clear build/logs and test cache$")

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name in test_targets:
            self.assertRegex(completion.stdout, rf"(?m)^{name}\t\[DESTRUCTIVE\] .*clear build/logs and test cache$")

        for name in report_targets:
            self.assertRegex(completion.stdout, rf"(?m)^{name}\t\[OVERWRITE\] ")

    def test_phpmetrics_help_discloses_missing_junit_fallback(self):
        description = (
            "[OVERWRITE] Generate a PhpMetrics HTML report; "
            "if build/logs/junit.xml is missing, run tests that clear build/logs and test cache"
        )

        for arguments in ((), ("GROUP=reports",)):
            with self.subTest(arguments=arguments):
                result = self.make("help", *arguments)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(help_entries(result.stdout)["phpmetrics"], description)

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )
        self.assertIn(f"phpmetrics\t{description}\n", completion.stdout)

    def test_analysis_help_discloses_cache_and_report_effects(self):
        descriptions = {
            "infection": "[DESTRUCTIVE] Run Infection mutation tests; "
                         "clear test cache and overwrite reports in build/infection",
            "psalm": "[DESTRUCTIVE] Analyze PHP code with Psalm; "
                     "clear application cache and overwrite build/psalm.json",
            "psalm-github": "[DESTRUCTIVE] Analyze PHP with Psalm using GitHub output and Shepherd; "
                            "clear application cache and overwrite build/psalm.json",
            "psalm-shepherd": "[DESTRUCTIVE] Analyze PHP with Psalm and submit to Shepherd; "
                              "clear application cache and overwrite build/psalm.json",
        }

        for group, names in (
            ("tests", ("infection",)),
            ("quality", ("psalm", "psalm-github", "psalm-shepherd")),
        ):
            for arguments in ((), (f"GROUP={group}",)):
                with self.subTest(group=group, arguments=arguments):
                    result = self.make("help", *arguments)

                    self.assertEqual(result.returncode, 0, result.stderr)

                    for name in names:
                        self.assertEqual(help_entries(result.stdout)[name], descriptions[name])

            colored = self.make("help", f"GROUP={group}", COLOR="always")

            self.assertEqual(colored.returncode, 0, colored.stderr)

            for name in names:
                self.assertRegex(
                    colored.stdout,
                    rf"(?m)    \033\[32m{name} +\033\[0m \033\[31m\[DESTRUCTIVE\] \033\[0m",
                )

        completion = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t{description}\n", completion.stdout)

    def test_pre_pr_help_identifies_host_only_commands(self):
        descriptions = {
            "pre-pr-checks": "Run locally reproducible checks selected for the PR commit range; "
                             "may overwrite reports and image tags",
            "pre-pr-checks-all": "Run every locally reproducible core PR check; "
                                 "may overwrite reports; builds images overwriting local pre-PR tags",
        }

        for arguments, color, no_color in (
            ((), "never", ""),
            (("GROUP=checks",), "always", ""),
            (("GROUP=checks",), "always", "1"),
        ):
            for compact in ("0", "1"):
                with self.subTest(arguments=arguments, color=color, no_color=no_color, compact=compact):
                    result = self.make("help", *arguments, f"HELP_COMPACT={compact}", COLOR=color, NO_COLOR=no_color)

                    self.assertEqual(result.returncode, 0, result.stderr)

                    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)

                    for name, description in descriptions.items():
                        if compact == "1":
                            match = re.search(
                                rf"(?m)^    {name} \[OVERWRITE\] \[HOST\]\n((?:      .+\n)+)",
                                plain,
                            )

                            self.assertIsNotNone(match)
                            assert match is not None

                            self.assertEqual(" ".join(line.strip() for line in match.group(1).splitlines()), description)
                        else:
                            self.assertEqual(help_entries(plain)[name], f"[OVERWRITE] [HOST] {description}")

        result = subprocess.run(
            ["bash", "scripts/make/make-help.sh", "--targets"],
            cwd=self.root, env=dict(os.environ, COLOR="never", NO_COLOR=""),
            capture_output=True, text=True, check=True,
        )

        for name, description in descriptions.items():
            self.assertIn(f"{name}\t[OVERWRITE] [HOST] {description}\n", result.stdout)

    def test_incomplete_or_invalid_metadata_fails_explicitly(self):
        makefile = self.root / "scripts/make/targets/quality.mk"
        original = makefile.read_text()
        registration = (
            "$(call REGISTER_TARGET,phpcs,quality,wrapped,,Check PHP coding standards)"
        )

        for replacement, error in (
            ("", "Missing help metadata: phpcs"),
            ("$(call REGISTER_TARGET,phpcs,unknown,wrapped)", "Invalid help metadata: phpcs"),
            ("$(call REGISTER_TARGET,phpcs,quality,wrapped,unknown)", "Invalid help metadata: phpcs"),
            ("$(call REGISTER_TARGET,phpcs,quality,unknown)", "Invalid execution metadata: phpcs"),
            (registration + "\n" + registration, "Duplicate target metadata: phpcs"),
            ("$(call REGISTER_TARGET,missing,quality,wrapped)\n" + registration,
             "Missing target description: missing"),
        ):
            with self.subTest(replacement=replacement):
                makefile.write_text(original.replace(registration, replacement))

                result = self.make("help")

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertNotIn("[OK]", result.stderr)

    def test_information_stdout_has_no_status_or_ansi_pollution(self):
        self.init_stats_repository()

        for target in ("configuration", "project-stats", "application-info", "tool-versions", "check-licenses"):
            with self.subTest(target=target):
                (self.root / target).touch()

                result = self.make(target, COLOR="always")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(all(
                    not line or line.startswith("  ")
                    for line in result.stdout.splitlines()
                ), result.stdout)

                status_lines = [
                    line for line in re.sub(r"\x1b\[[0-9;]*m", "", result.stderr).splitlines()
                    if line
                ]

                self.assertRegex(status_lines[0], r"^\[RUN\] ")
                self.assertRegex(status_lines[-1], r"^\[OK\] ")
                self.assertNotRegex(result.stdout, r"\[(RUN|OK|INFO|FAIL)\]")

                if target not in ("tool-versions", "project-stats", "check-licenses"):
                    self.assertNotIn("\x1b", result.stdout)

                self.assertEqual(result.stderr.count("[OK]"), 1)

                if target == "configuration":
                    self.assertEqual(json.loads(result.stdout), {"fixture": True})

                if target == "check-licenses":
                    plain = self.unindent_make_output(
                        re.sub(r"\x1b\[[0-9;]*m", "", result.stdout),
                    )

                    self.assertIn("\x1b[34m", result.stdout)
                    self.assertEqual(
                        {line.strip() for line in plain.splitlines()},
                        {"2 MIT", "1 MIT OR Apache-2.0", "1 UNSPECIFIED"},
                    )

                if target == "project-stats":
                    plain = self.unindent_make_output(
                        re.sub(r"\x1b\[[0-9;]*m", "", result.stdout),
                    )

                    self.assertIn("\x1b[", result.stdout)
                    self.assertTrue(plain.startswith("Project file statistics"))
                    self.assertRegex(plain, r"(?m)^Total\s+1\s+1$")

    def test_license_summary_disables_xdebug_without_hiding_composer_errors(self):
        result = self.make("check-licenses", XDEBUG_MODE="debug", CHECK_VERSION_XDEBUG="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Xdebug:", result.stderr)
        self.assertIn("MIT", result.stdout)

        result = self.make(
            "check-licenses", XDEBUG_MODE="debug", CHECK_VERSION_XDEBUG="1", FAIL_COMMAND="composer",
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("native failure diagnostic", result.stderr)
        self.assertNotIn("Xdebug:", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

    def test_license_summary_colors_follow_native_policy(self):
        plain = self.make("check-licenses", COLOR="never")

        for color, no_color, expected in (
            ("always", "", True), ("never", "", False),
            ("always", "1", False), ("auto", "", False),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = self.make("check-licenses", COLOR=color, NO_COLOR=no_color, TERM="xterm")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[" in result.stdout, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), plain.stdout)
                self.assertNotIn("\x1b", plain.stdout)

        for term, no_color, expected in (("xterm", "", True), ("dumb", "", False), ("xterm", "1", False)):
            with self.subTest(term=term, no_color=no_color):
                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                    CALLS=str(self.calls), COLOR="auto", NO_COLOR=no_color, TERM=term,
                    FAIL_COMMAND="", NVM_DIR=str(self.root / "missing-nvm"),
                )

                environment.pop("NATIVE_COLOR", None)

                master, slave = pty.openpty()

                try:
                    result = subprocess.run(
                        ["bash", "scripts/make/make.sh", "APPLICATION_CONFIG=fixture.json",
                         "INSIDE_DOCKER_CONTAINER=1", "check-licenses"],
                        cwd=self.root, env=environment, stdout=slave, stderr=subprocess.PIPE, check=False,
                    )

                    os.close(slave)
                    slave = -1

                    output = os.read(master, 65536).decode().replace("\r\n", "\n")
                finally:
                    os.close(master)

                    if slave != -1:
                        os.close(slave)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[" in output, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", output), plain.stdout)

    def test_project_stats_color_respects_native_policy(self):
        self.init_stats_repository()

        plain = self.make("project-stats", COLOR="never")
        forced = self.make("project-stats", COLOR="always")
        disabled = self.make("project-stats", COLOR="always", NO_COLOR="1")
        automatic = self.make("project-stats", COLOR="auto", TERM="xterm")

        for result in (plain, forced, disabled, automatic):
            self.assertEqual(result.returncode, 0, result.stderr)

        self.assertIn("\x1b[1;34mProject file statistics\x1b[0m", forced.stdout)

        plain_output = self.unindent_make_output(plain.stdout)

        self.assertEqual(
            self.unindent_make_output(re.sub(r"\x1b\[[0-9;]*m", "", forced.stdout)),
            plain_output,
        )
        self.assertEqual(self.unindent_make_output(disabled.stdout), plain_output)
        self.assertEqual(self.unindent_make_output(automatic.stdout), plain_output)

        environment = dict(os.environ, COLOR="auto", NO_COLOR="", TERM="xterm")

        environment.pop("NATIVE_COLOR", None)

        for overrides, expect_color in (
            ({}, True),
            ({"TERM": "dumb"}, False),
            ({"NO_COLOR": "1"}, False),
        ):
            with self.subTest(overrides=overrides):
                master, slave = pty.openpty()

                try:
                    result = subprocess.run(
                        ["bash", "scripts/reports/project-stats.sh"], cwd=self.root,
                        env=dict(environment, **overrides),
                        stdout=slave, stderr=subprocess.PIPE, check=False,
                    )

                    os.close(slave)
                    slave = -1

                    terminal_output = os.read(master, 65536).decode()
                finally:
                    os.close(master)

                    if slave != -1:
                        os.close(slave)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[" in terminal_output, expect_color)
                self.assertEqual(
                    re.sub(r"\x1b\[[0-9;]*m", "", terminal_output).replace("\r\n", "\n"),
                    plain_output,
                )

        for native, no_color, expect_color in (
            ("always", "", True), ("never", "", False), ("always", "1", False),
        ):
            with self.subTest(native=native, no_color=no_color):
                result = subprocess.run(
                    ["bash", "scripts/reports/project-stats.sh"], cwd=self.root,
                    env=dict(environment, COLOR="never", NATIVE_COLOR=native, NO_COLOR=no_color),
                    capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[" in result.stdout, expect_color)
                self.assertEqual(
                    re.sub(r"\x1b\[[0-9;]*m", "", result.stdout),
                    plain_output,
                )

    def test_project_stats_counts_tracked_working_tree_files_and_text_lines(self):
        self.init_stats_repository()

        (self.root / "docs").mkdir()
        (self.root / "docs/guide.MD").write_bytes(b"one\ntwo\npartial")
        (self.root / "docs/a name.md").write_bytes(b"three\n" * 1000)
        (self.root / "docs/image.PNG").write_bytes(b"not text\n" * 8000 + b"\0binary\n")
        (self.root / "Makefile.fixture").write_bytes(b"make\n")
        (self.root / "LICENSE").write_bytes(b"license\n")
        (self.root / ".example").write_bytes(b"config\n")
        (self.root / "untracked.sh").write_bytes(b"ignored\n")
        (self.root / "docs/link.md").symlink_to("guide.MD")

        for name in (
            "composer.lock", "docs/symfony.lock", "docs/package-lock.json",
            "docs/npm-shrinkwrap.json", "docs/pnpm-lock.yaml", "docs/bun.lockb",
            "docs/app.min.js", "docs/app.min.css", "docs/app.js.map", "docs/app.css.map",
            "config/reference.php", "docker/nginx/ssl/rootCA.key", "docker/nginx/ssl/rootCA.pem",
            "docker/nginx/ssl/tls.crt", "docker/nginx/ssl/tls.csr", "docker/nginx/ssl/tls.key",
        ):
            file = self.root / name

            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"generated\n" * 100)

        (self.root / "docs/LockedUser.php").write_bytes(b"source\n")
        (self.root / "docs/app.js").write_bytes(b"source\n")

        subprocess.run(
            ["git", "add", "--", "docs", "Makefile.fixture", "LICENSE", ".example",
             "composer.lock", "config", "docker"],
            cwd=self.root, check=True, capture_output=True,
        )

        (self.root / "composer.lock").unlink()
        (self.root / "src/Example.php").write_bytes(b"modified\nworking tree\n")

        result = self.make("project-stats")

        self.assertEqual(result.returncode, 0, result.stderr)

        stdout = self.unindent_make_output(result.stdout)
        lines = stdout.splitlines()

        self.assertEqual(lines[:3], [
            "Project file statistics", "Tracked working-tree files (excluding generated artifacts)", "",
        ])
        self.assertEqual(lines[3], "File type       Files  Text lines")
        self.assertEqual(lines[4], "--------------  -----  ----------")

        summary_index = lines.index("Summary")
        table = lines[4:lines.index("Project areas") - 1]

        self.assertEqual(table[-2], lines[4])
        self.assertTrue(all(len(line) == len(lines[3]) for line in table))
        self.assertEqual(lines[summary_index:], [
            "Summary",
            "  Included files: 10",
            "  File types:    7",
            "  Text lines:    1,009",
            "",
            "  Most files:",
            "    .md: 3 files",
            "    .php: 2 files",
            "    (no extension): 1 file",
            "",
            "  Most text lines:",
            "    .md: 1,002 lines",
            "    .php: 3 lines",
            "    (no extension): 1 line",
        ])

        rows = {}

        for line in table:
            match = re.fullmatch(r"(.+?)\s+([\d,]+)\s+([\d,]+)", line)

            if match:
                rows[match[1]] = tuple(int(value.replace(",", "")) for value in match.groups()[1:])

        self.assertIn("1,002", stdout)
        self.assertEqual(rows, {
            ".example": (1, 1),
            ".fixture": (1, 1),
            ".js": (1, 1),
            ".md": (3, 1002),
            ".php": (2, 3),
            ".png": (1, 0),
            "(no extension)": (1, 1),
            "Total": (10, 1009),
        })
        self.assertNotIn(".sh", rows)
        self.assertRegex(stdout, r"(?m)^  Source\s+1\s+2$")
        self.assertRegex(stdout, r"(?m)^  Other\s+9\s+1,007$")
        self.assertIn("  Lockfiles:           6\n", stdout)
        self.assertIn("  Generated artifacts: 10\n", stdout)
        self.assertIn("  Files:      0 tests / 1 source\n", stdout)
        self.assertIn("  Text lines: 0 tests / 2 source\n", stdout)

    def test_project_stats_pr_changes_compare_merge_base_and_exclude_generated(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

        def git(*args):
            return subprocess.run(
                ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
                cwd=self.root, text=True, capture_output=True, check=True,
            ).stdout.strip()

        (self.root / "src/old.php").write_text("one\ntwo\n")
        (self.root / "src/delete.php").write_text("deleted\n")
        (self.root / "src/moved.php").write_text("moved\n")
        (self.root / "composer.lock").write_text("old\n")
        git("add", "src/old.php", "src/delete.php", "src/moved.php", "composer.lock")
        git("commit", "-qm", "base")
        original = git("rev-parse", "HEAD")

        (self.root / "src/old.php").write_text("one\nchanged\n")
        (self.root / "src/delete.php").unlink()
        (self.root / "src/moved.php").rename(self.root / "tests/moved.php")
        (self.root / "tests/new.php").write_text("test\n")
        (self.root / "tests/binary.dat").write_bytes(b"binary\0data")
        (self.root / "composer.lock").write_text("new\n")

        git("add", "-A", "--", "src/old.php", "src/delete.php", "src/moved.php", "tests", "composer.lock")
        git("commit", "-qm", "feature")
        head = git("rev-parse", "HEAD")

        git("switch", "--detach", original)

        (self.root / "src/base-only.php").write_text("base only\n")
        git("add", "src/base-only.php")
        git("commit", "-qm", "base advanced")
        base = git("rev-parse", "HEAD")
        command = ["python3", "scripts/reports/project-stats.py", "--base", base, "--head", head]

        result = subprocess.run(command, cwd=self.root, text=True, capture_output=True, check=False)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"(?m)^Source\s+0\s+2\s+1\s+1\s+3\s+0$")
        self.assertRegex(result.stdout, r"(?m)^Tests\s+3\s+0\s+0\s+2\s+0\s+1$")
        self.assertRegex(result.stdout, r"(?m)^Other\s+0\s+0\s+0\s+0\s+0\s+0$")
        self.assertRegex(result.stdout, r"(?m)^Total\s+3\s+2\s+1\s+3\s+3\s+1$")
        self.assertIn("Renames count as an addition and a deletion", result.stdout)

        for arguments in (
            (f"BASE_SHA={base}", f"HEAD_SHA={head}"),
            (),
        ):
            for grouped in ("0", "1"):
                with self.subTest(arguments=arguments, grouped=grouped):
                    mapped = self.make(
                        "project-stats", *arguments, BASE_SHA=base, HEAD_SHA=head,
                        OUTPUT_RUN_GROUPED=grouped,
                        OUTPUT_RUN_TARGET="project-stats" if grouped == "1" else "",
                        OUTPUT_RUN_TARGET_ACTIVE="",
                    )

                    self.assertEqual(mapped.returncode, 0, mapped.stderr)
                    self.assertEqual(self.unindent_make_output(mapped.stdout), result.stdout)
                    self.assertIn("[OK]", mapped.stderr)

        wrapper = subprocess.run(
            ["bash", "scripts/reports/project-stats.sh", "--base", base, "--head", head],
            cwd=self.root, text=True, capture_output=True, check=False,
        )

        self.assertEqual(wrapper.returncode, 0, wrapper.stderr)
        self.assertEqual(wrapper.stdout, result.stdout)

        for arguments, expected in (
            ((f"BASE_SHA={base}",), "must be supplied together"),
            ((f"HEAD_SHA={head}",), "must be supplied together"),
            (("BASE_SHA=", "HEAD_SHA="), "must be supplied together"),
            (("BASE_SHA=invalid", f"HEAD_SHA={head}"), "Both revisions must be full commit IDs"),
            (("BASE_SHA=--help; literal", f"HEAD_SHA={head}"), "Both revisions must be full commit IDs"),
            ((f"BASE_SHA={'0' * 40}", f"HEAD_SHA={head}"), "Project statistics failed:"),
        ):
            with self.subTest(arguments=arguments):
                failed = self.make("project-stats", *arguments)

                self.assertNotEqual(failed.returncode, 0)
                self.assertIn(expected, failed.stderr)
                self.assertNotIn("[OK]", failed.stderr)
                self.assertEqual(failed.stdout, "")

        invalid = subprocess.run(
            ["python3", "scripts/reports/project-stats.py", "--base", "invalid", "--head", head],
            cwd=self.root, text=True, capture_output=True, check=False,
        )

        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("Both revisions must be full commit IDs", invalid.stderr)

    def test_project_stats_supports_empty_index_and_reports_missing_git_repository(self):
        result = self.make("project-stats")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Project statistics failed:", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, capture_output=True)

        result = self.make("project-stats")

        self.assertEqual(result.returncode, 0, result.stderr)

        stdout = self.unindent_make_output(result.stdout)

        self.assertRegex(stdout, r"(?m)^Total\s+0\s+0$")
        self.assertTrue(stdout.endswith(
            "Summary\n  Included files: 0\n  File types:    0\n  Text lines:    0\n"
            "\n  Most files:\n    None\n\n  Most text lines:\n    None\n"
        ))

        (self.root / "image.png").write_bytes(b"binary\0\n")

        subprocess.run(["git", "add", "--", "image.png"], cwd=self.root, check=True, capture_output=True)

        result = self.make("project-stats")

        self.assertEqual(result.returncode, 0, result.stderr)

        stdout = self.unindent_make_output(result.stdout)

        self.assertTrue(stdout.endswith(
            "\n  Most files:\n    .png: 1 file\n\n  Most text lines:\n    None\n"
        ))

    def test_information_pipeline_and_process_failures_propagate(self):
        for target, command in (
            ("configuration", "jq"), ("application-info", "console"),
            ("tool-versions", "php"), ("check-licenses", "composer"), ("check-licenses", "jq"),
        ):
            result = self.make(target, FAIL_COMMAND=command)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("native failure diagnostic", result.stderr)
            self.assertIn("[FAIL]", result.stderr)
            self.assertNotIn("[OK]", result.stderr)

        self.init_stats_repository()

        (self.root / "src").rename(self.root / "missing-src")

        result = self.make("project-stats")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Project statistics failed:", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

    def test_tool_versions_reports_installed_packages_and_runtime_inventory(self):
        tool = self.root / "tools/fixture"
        metadata = tool / "vendor/composer"

        metadata.mkdir(parents=True)
        (tool / "composer.json").write_text(json.dumps({
            "require-dev": {"example/analyzer": "9.0.0"}
        }))
        (tool / "composer.lock").write_text("not installed metadata")
        (metadata / "installed.json").write_text(json.dumps({"packages": [
            {"name": "example/analyzer", "version": "1.2.3"},
            {"name": "squizlabs/php_codesniffer", "version": "3.4.5"},
            {"name": "cmgmyr/phploc", "version": "8.0.6"},
            {"name": "example/transitive-library", "version": "2.0.0"},
            {"name": "roave/security-advisories", "version": "dev-latest"},
        ]}))

        result = self.make("tool-versions")

        self.assertEqual(result.returncode, 0, result.stderr)

        stdout = self.unindent_make_output(result.stdout)

        for heading in (
            "Platform versions", "Project main dependencies",
            "Installed PHP development packages",
            "Python tooling", "Node.js tooling", "Shell and supporting tools",
            "Optional security and workflow validators on PATH",
        ):
            self.assertIn(heading, stdout)

        self.assertIn("example/analyzer: 1.2.3", stdout)
        self.assertIn("squizlabs/php_codesniffer: 3.4.5", stdout)
        self.assertIn("cmgmyr/phploc: 8.0.6", stdout)
        self.assertNotIn("9.0.0", stdout)
        self.assertNotIn("example/transitive-library", stdout)
        self.assertNotIn("roave/security-advisories", stdout)
        self.assertNotIn("Workflow validator downloads and npx caches", stdout)
        self.assertTrue(stdout.startswith(
            "\nDevelopment environment tool inventory (current container)\n"))

        platform, dependencies = stdout.split("\nProject main dependencies\n", 1)

        self.assertIn("Node.js: native information", platform)
        self.assertIn("Python fixture version", platform)
        self.assertNotIn("native Composer version", platform)
        self.assertIn("OS: ", platform)
        self.assertIn("Architecture: ", platform)
        self.assertIn("Symfony: v8.1.11", platform)

        runtime = dependencies.split("\nTooling\n")[0]

        self.assertIn("example/runtime: 2.3.4 - Runtime dependency introduction", runtime)
        self.assertNotIn("phpunit/phpunit", runtime)
        self.assertNotIn("example/transitive", runtime)
        self.assertNotIn("native Composer version", runtime)

        development = dependencies.split("\n  Installed PHP development packages\n")[1]
        project, isolated = development.split(
            "    Isolated tool packages (tools/*/composer.json)\n", 1)

        self.assertIn("    Project packages (composer.json require-dev)\n", project)
        self.assertIn("      phpunit/phpunit: 13.4.6", project)
        self.assertNotIn("example/analyzer", project)
        self.assertNotIn("example/runtime", project)
        self.assertNotIn("phpunit/phpunit", isolated)
        self.assertEqual(stdout.count("Node.js: "), 1)
        self.assertIn("      tools/fixture\n        example/analyzer: 1.2.3", stdout)
        self.assertEqual(
            [line for line in stdout.splitlines() if line and not line.startswith(" ")],
            ["Development environment tool inventory (current container)",
             "Platform versions", "PHP runtime extensions and debugging",
             "Project main dependencies", "Tooling"],
        )

        tooling = stdout.split("\nTooling\n", 1)[1]

        for heading in ("Installed PHP development packages", "Python tooling",
                        "Node.js tooling", "Shell and supporting tools",
                        "Optional security and workflow validators on PATH"):
            self.assertIn(f"\n  {heading}\n", tooling)

        for line in stdout.splitlines():
            if line.strip() and line not in (
                "Development environment tool inventory (current container)",
                "Platform versions", "Project main dependencies", "Tooling",
                "PHP runtime extensions and debugging",
                "Installed PHP development packages", "Python tooling",
                "Node.js tooling", "Shell and supporting tools",
                "Optional security and workflow validators on PATH",
            ):
                self.assertTrue(line.startswith("  "), line)

        calls = self.calls.read_text()

        for arguments in (
            "php --version", "php-fpm --version",
            "composer --version --no-ansi", "python3 --version", "python3 -m pip --version",
            "python3 -m pip list --disable-pip-version-check --format=columns",
            "node --version", "pnpm --version", "pnpm list --global --depth=0",
        ):
            self.assertIn(arguments, calls)

        self.assertNotRegex(calls, r"\b(install|update|npx|dlx|add)\b")

    def test_stack_inventory_queries_running_services_and_preserves_failures(self):
        docker = self.root / "bin/docker"

        docker.write_text("""#!/bin/bash
printf '%s\\n' "$*" >> "$CALLS"
case "$*" in
    'version --format '*) echo '  Docker client: fixture / Engine: fixture' ;;
    'compose version --short') echo 'fixture-compose' ;;
    'compose ps --services --status running') printf '%s\\n' "${SERVICES:-nginx}" ;;
    'compose exec -T nginx nginx -v') echo 'nginx version: fixture' >&2 ;;
    'compose exec -T mariadb mariadbd --version')
        echo 'MariaDB diagnostic' >&2
        exit 7 ;;
    *) exit 99 ;;
esac
""")

        for services, status in (("nginx", 0), ("nginx\nmariadb", 7)):
            result = subprocess.run(
                ["bash", "scripts/reports/tool-versions.sh", "--stack", "docker", "compose"],
                cwd=self.root, capture_output=True, text=True, check=False,
                env=dict(os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                         CALLS=str(self.calls), COLOR="never", SERVICES=services),
            )

            self.assertEqual(result.returncode, status, result.stderr)
            self.assertIn("Docker client: fixture / Engine: fixture", result.stdout)
            self.assertIn("Docker Compose: fixture-compose", result.stdout)
            self.assertIn("nginx version: fixture", result.stdout)

            if status == 0:
                self.assertIn("mariadb: service not running", result.stdout)
            else:
                self.assertIn("MariaDB diagnostic", result.stderr)

        self.assertNotRegex(self.calls.read_text(), r"\b(up|start|run)\b")

    def test_inventory_rejects_host_execution_before_querying_tools(self):
        script = self.root / "scripts/reports/tool-versions.sh"

        script.write_text(script.read_text().replace(
            "[ ! -f /.dockerenv ]", "[ ! -f /fixture-no-container-marker ]"))

        for arguments, expected in (
            ([], "make tool-versions"),
            (["--production"], "make tool-versions-production"),
        ):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    ["bash", "scripts/reports/tool-versions.sh", *arguments],
                    cwd=self.root, capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, 1)
                self.assertIn("not on the Docker host", result.stderr)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("command not found", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(self.calls.exists())

    def prepare_production_docker(self):
        """Mock only read-only production Compose queries and direct inventory exec."""
        docker = self.root / "bin/docker"

        docker.write_text("""#!/bin/bash
printf 'docker %s\\n' "$*" >> "$CALLS"
if [ "$*" = "${FAIL_DOCKER_CALL:-}" ]; then
    echo 'production Docker diagnostic' >&2
    exit 7
fi
case "$*" in
    info) exit 0 ;;
    'version --format '*) echo 'Docker client: fixture / Engine: fixture'; exit 0 ;;
esac
[ "$1 $2 $3 $4 $5" = 'compose -f compose.yaml -f compose.prod.yaml' ] || exit 99
shift 5
case "$*" in
    version) exit 0 ;;
    'version --short') echo 'fixture-compose' ;;
    'ps --all --format {{.Service}}|{{.State}}|{{.Health}} php')
        printf '%s\\n' "${PHP_STATE:-php|running|}" ;;
    'ps --services --status running') printf '%s\\n' "${SERVICES:-nginx}" ;;
    'exec -T nginx nginx -v') echo 'nginx version: fixture' >&2 ;;
    'exec -T mariadb mariadbd --version') echo 'MariaDB version: fixture' ;;
    'exec -T -w /app --env COLOR --env NO_COLOR --env NATIVE_COLOR php bash scripts/reports/tool-versions.sh --production')
        exec bash scripts/reports/tool-versions.sh --production ;;
    *) echo "Unexpected production Docker call: $*" >&2; exit 99 ;;
esac
""")

    def test_production_targets_query_only_selected_services_and_preserve_output(self):
        self.prepare_production_docker()

        for target in ("tool-versions-production", "tool-versions-stack-production"):
            for grouped in ("0", "1"):
                with self.subTest(target=target, grouped=grouped):
                    result = self.make(
                        target, "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
                        GITHUB_WORKFLOW="fixture-ci", OUTPUT_RUN_GROUPED=grouped,
                        OUTPUT_RUN_TARGET=target if grouped == "1" else "",
                        OUTPUT_RUN_TARGET_ACTIVE="", COLOR="always", NO_COLOR="1",
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("[RUN] Read production", result.stderr)
                    self.assertIn("[OK] Production", result.stderr)
                    self.assertNotIn("\033", result.stdout + result.stderr)

                    calls = self.calls.read_text()

                    self.assertNotIn("docker/ci-compose.yaml", calls)
                    self.assertNotIn("scripts/make/make.sh", calls)
                    self.assertNotRegex(calls, r"\b(up|start|run|install|update)\b")

                    if target == "tool-versions-production":
                        self.assertIn(
                            "exec -T -w /app --env COLOR --env NO_COLOR --env NATIVE_COLOR "
                            "php bash scripts/reports/tool-versions.sh --production", calls,
                        )
                        self.assertIn("  Production runtime inventory", result.stdout)
                        self.assertIn("    example/runtime: 2.3.4", result.stdout)
                        self.assertNotRegex(calls, r"/bin/(phpunit|console|npm|node|composer)\b| -m pip ")
                    else:
                        self.assertIn("  Stack platform versions", result.stdout)
                        self.assertIn("    nginx version: fixture", result.stdout)
                        self.assertIn("    mariadb: service not running", result.stdout)

            colored = self.make(
                target, "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
                COLOR="always",
            )

            self.assertEqual(colored.returncode, 0, colored.stderr)
            self.assertIn("\033[34m", colored.stdout)

    def test_production_targets_preserve_query_and_inventory_failures(self):
        self.prepare_production_docker()

        prefix = "compose -f compose.yaml -f compose.prod.yaml"

        for target, failure in (
            ("tool-versions-production", "info"),
            ("tool-versions-production", f"{prefix} version"),
            ("tool-versions-production",
             f"{prefix} ps --all --format {{{{.Service}}}}|{{{{.State}}}}|{{{{.Health}}}} php"),
            ("tool-versions-production",
             f"{prefix} exec -T -w /app --env COLOR --env NO_COLOR --env NATIVE_COLOR "
             "php bash scripts/reports/tool-versions.sh --production"),
            ("tool-versions-stack-production", f"{prefix} version --short"),
            ("tool-versions-stack-production", f"{prefix} ps --services --status running"),
            ("tool-versions-stack-production", f"{prefix} exec -T nginx nginx -v"),
            ("tool-versions-stack-production", f"{prefix} exec -T mariadb mariadbd --version"),
        ):
            with self.subTest(target=target, failure=failure):
                result = self.make(
                    target, "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
                    FAIL_DOCKER_CALL=failure, SERVICES="nginx\nmariadb",
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("production Docker diagnostic", result.stdout + result.stderr)
                self.assertIn("[FAIL]", result.stderr)
                self.assertNotIn("[OK]", result.stderr)

        stopped = self.make(
            "tool-versions-production", "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
            PHP_STATE="php|exited|",
        )

        self.assertNotEqual(stopped.returncode, 0)
        self.assertIn("stopped or not running", stopped.stderr)
        self.assertIn("(make tool-versions-production)", stopped.stderr)
        self.assertIn("make help GROUP=lifecycle", stopped.stderr)
        self.assertNotRegex(self.calls.read_text(), re.compile(r"^docker .* exec ", re.MULTILINE))

        (self.root / "vendor/composer/installed.json").unlink()

        missing = self.make(
            "tool-versions-production", "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
        )

        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("installed.json", missing.stderr)
        self.assertNotIn("[OK]", missing.stderr)

    def test_production_inventory_uses_only_runtime_tools(self):
        for name in ("node", "pnpm", "python3", "composer"):
            (self.root / "bin" / name).write_text("#!/bin/sh\nexit 99\n")

        result = subprocess.run(
            ["bash", "scripts/reports/tool-versions.sh", "--production"],
            cwd=self.root, capture_output=True, text=True, check=False,
            env=dict(os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                     CALLS=str(self.calls), COLOR="never", FAIL_COMMAND=""),
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Production runtime inventory (current container)", result.stdout)
        self.assertIn("Loaded PHP extensions", result.stdout)
        self.assertIn("example/runtime: 2.3.4 - Runtime dependency introduction",
                      result.stdout)
        self.assertNotIn("Tooling", result.stdout)
        self.assertNotIn("phpunit/phpunit", result.stdout)
        self.assertNotRegex(self.calls.read_text(), r"phpunit|console|pip|npm|node")

        failed = subprocess.run(
            ["bash", "scripts/reports/tool-versions.sh", "--invalid"],
            cwd=self.root, capture_output=True, text=True, check=False,
        )

        self.assertEqual(failed.returncode, 64)
        self.assertIn("Usage:", failed.stderr)

    def test_tool_versions_disables_debugger_without_hiding_diagnostics(self):
        result = self.make("tool-versions", XDEBUG_MODE="debug", CHECK_VERSION_XDEBUG="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Xdebug: [Step Debug]", result.stdout + result.stderr)

        failed = self.make("tool-versions", XDEBUG_MODE="debug",
                           CHECK_VERSION_XDEBUG="1", FAIL_COMMAND="composer")

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("native failure diagnostic", failed.stderr)
        self.assertNotIn("[OK]", failed.stderr)

    def test_tool_versions_filters_diagnostic_categories_not_specific_messages(self):
        for failed_command in ("", "composer"):
            with self.subTest(failed_command=failed_command):
                result = self.make("tool-versions", COLOR="always", VERSION_DIAGNOSTICS="1",
                                   FAIL_COMMAND=failed_command)

                self.assertEqual(result.returncode == 0, not failed_command,
                                 result.stderr)
                self.assertNotIn("deprecation", result.stderr)
                self.assertNotIn("get more detailed diagnostics", result.stderr)
                self.assertNotIn("PHP version 9.9.9", result.stderr)
                self.assertIn("Composer warning: Keep this warning", result.stderr)

                if failed_command:
                    self.assertIn("native failure diagnostic", result.stderr)
                    self.assertNotIn("[OK]", result.stderr)

    def test_tool_versions_colors_respect_shared_controls(self):
        thefuck = self.root / "bin/thefuck"

        thefuck.write_text("#!/bin/sh\nprintf 'The Fuck fixture version\\n' >&2\n")
        thefuck.chmod(0o755)

        tool = self.root / "tools/fixture"
        metadata = tool / "vendor/composer"

        metadata.mkdir(parents=True)
        (tool / "composer.json").write_text(json.dumps({
            "require-dev": {"example/analyzer": "*"}
        }))
        (metadata / "installed.json").write_text(json.dumps({"packages": [
            {"name": "example/analyzer", "version": "1.2.3"},
        ]}))

        plain = self.make("tool-versions", COLOR="never")
        colored = self.make("tool-versions", COLOR="always")
        no_color = self.make("tool-versions", COLOR="always", NO_COLOR="1")

        for result in (plain, colored, no_color):
            self.assertEqual(result.returncode, 0, result.stderr)

        self.assertIn("\033[34mPlatform versions\033[0m", colored.stdout)
        self.assertIn("\033[34mProject main dependencies\033[0m", colored.stdout)
        self.assertIn("\033[32mnative information\033[0m", colored.stdout)
        self.assertIn("  \033[32mnative information\033[0m", colored.stdout)

        for label in ("Node.js", "pnpm"):
            self.assertIn(f"  \033[32m{label}: native information\033[0m",
                          colored.stdout)

        self.assertIn("  \033[32mthefuck: The Fuck fixture version\033[0m",
                      colored.stdout)
        self.assertIn("    \033[32mexample/analyzer: 1.2.3\033[0m", colored.stdout)
        self.assertIn("  \033[34mInstalled packages\033[0m", colored.stdout)
        self.assertIn("  \033[34mGlobal packages\033[0m", colored.stdout)

        for line in colored.stdout.splitlines():
            if line.startswith("  ") and line.strip():
                self.assertRegex(line, r"^ +\x1b\[(32|33|34)m.+\x1b\[0m$")

        self.assertNotIn("\033", plain.stdout)
        self.assertNotIn("\033", no_color.stdout)
        self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", colored.stdout), plain.stdout)

    def test_tool_versions_handles_missing_optional_tools_and_packages_explicitly(self):
        tool = self.root / "tools/missing"

        tool.mkdir(parents=True)
        (tool / "composer.json").write_text("{}")

        for name in ("node", "pnpm"):
            (self.root / "bin" / name).unlink()

        for name in ("bash", "basename", "dirname", "sed", "awk", "uname"):
            executable = shutil.which(name)

            assert executable is not None, f"{name} is required for this test"

            (self.root / "bin" / name).symlink_to(executable)

        result = subprocess.run(
            ["/bin/bash", "scripts/reports/tool-versions.sh"],
            cwd=self.root, capture_output=True, text=True, check=False,
            env=dict(os.environ, PATH=str(self.root / "bin"),
                     NVM_DIR=str(self.root / "missing-nvm"), CALLS=str(self.calls),
                     FAIL_COMMAND=""),
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tools/missing: dependencies not installed", result.stdout)

        for label in ("phpdbg", "Node.js", "pnpm", "thefuck", "ShellCheck"):
            self.assertIn(f"{label}: not installed or not on PATH", result.stdout)

    def test_tool_versions_propagates_runtime_and_metadata_failures(self):
        for command in ("python3", "node", "pnpm"):
            with self.subTest(command=command):
                result = self.make("tool-versions", FAIL_COMMAND=command)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("native failure diagnostic", result.stderr)
                self.assertNotIn("[OK]", result.stderr)

        tool = self.root / "tools/broken"
        metadata = tool / "vendor/composer"

        metadata.mkdir(parents=True)
        (tool / "composer.json").write_text("{}")
        (metadata / "installed.json").write_text("invalid json")

        result = self.make("tool-versions")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("parse error", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

    def test_tool_versions_loads_existing_nvm_for_noninteractive_node(self):
        runtime = self.root / "node-runtime"

        runtime.mkdir()

        for name in ("node", "pnpm"):
            (self.root / "bin" / name).rename(runtime / name)

        for name in ("bash", "basename", "dirname", "sed", "awk", "uname"):
            executable = shutil.which(name)

            assert executable is not None, f"{name} is required for this test"

            (self.root / "bin" / name).symlink_to(executable)

        nvm = self.root / "nvm"

        nvm.mkdir()
        (nvm / "nvm.sh").write_text(
            f'export PATH="{runtime}:$PATH"\n'
            'nvm() {\n'
            '    [ "$#" -eq 1 ] && [ "$1" = --version ] || return 64\n'
            '    printf "fixture-nvm-version\\n"\n'
            '}\n'
        )

        result = subprocess.run(
            ["/bin/bash", "scripts/reports/tool-versions.sh"],
            cwd=self.root, capture_output=True, text=True, check=False,
            env=dict(os.environ, PATH=str(self.root / "bin"),
                     NVM_DIR=str(nvm), CALLS=str(self.calls), FAIL_COMMAND=""),
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Node.js: native information", result.stdout)
        self.assertIn("pnpm: native information", result.stdout)
        self.assertIn("nvm: fixture-nvm-version", result.stdout)
        self.assertIn("pnpm list --global --depth=0", self.calls.read_text())

    def test_image_digest_and_platform_stdout_excludes_status_banners(self):
        jq = self.root / "bin/jq"

        jq.write_text('#!/bin/sh\nexec /usr/bin/jq "$@"\n')
        jq.chmod(0o755)

        for target in ("docker-image-digest", "docker-builder-platforms"):
            result = self.make(target, "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
                               "IMAGE=fixture:latest")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotRegex(result.stdout, r"\[(RUN|OK|INFO|FAIL)\]|\x1b")
            self.assertIn("[RUN]", result.stderr)
            self.assertIn("[OK]", result.stderr)

            if target == "docker-image-digest":
                self.assertIn("Digest:     sha256:fixture", result.stdout)
                self.assertIn("FROM fixture:latest@sha256:fixture", result.stdout)
            else:
                self.assertIn("Platforms:  linux/amd64, linux/arm64", result.stdout)
                self.assertIn("Build targets reported for the first builder node.", result.stdout)

    def test_docker_reports_indent_details_beneath_top_level_statuses(self):
        result = self.make(
            "docker-builder-platforms", "INSIDE_DOCKER_CONTAINER=0",
            "INSIDE_CONTAINER_RUNTIME=0", merged_output=True,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stdout, r"\A\[RUN\] Inspect buildx builder platforms\n")
        self.assertIn("\n  Buildx builder\n  Current builder and first node\n", result.stdout)
        self.assertIn("\n  Field descriptions\n    Name       Current buildx builder.\n", result.stdout)
        self.assertRegex(result.stdout, r"\n\[OK\] Inspect buildx builder platforms\n$")
        self.assertNotIn("\nBuildx builder\n", result.stdout)

        jq = self.root / "bin/jq"

        jq.write_text('#!/bin/sh\nexec /usr/bin/jq "$@"\n')
        jq.chmod(0o755)
        (self.root / "Dockerfile").write_text("FROM fixture:latest\n")
        (self.root / "docker/example").mkdir(parents=True)
        (self.root / "docker/example/Dockerfile").write_text("FROM fixture:latest\n")

        result = self.make(
            "docker-image-digest", "INSIDE_DOCKER_CONTAINER=0",
            "INSIDE_CONTAINER_RUNTIME=0", "IMAGE=fixture:latest", merged_output=True,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stdout, r"\A\[RUN\] Inspecting fixture:latest\n")
        self.assertIn("\n  Media type: application/vnd.oci.image.index.v1+json\n", result.stdout)
        self.assertIn("\n  Digest:     sha256:fixture\n", result.stdout)
        self.assertIn("\n  Platforms:  linux/amd64 linux/arm64\n", result.stdout)
        self.assertIn(
            "\n  Pin reference:\n\n      FROM fixture:latest@sha256:fixture\n",
            result.stdout,
        )
        self.assertIn("\n  Dockerfile:1:FROM fixture:latest\n", result.stdout)
        self.assertIn("\n  docker/example/Dockerfile:1:FROM fixture:latest\n", result.stdout)
        self.assertIn(
            "\n  [INFO] Lines above use the same image; update those to the new pin reference\n",
            result.stdout,
        )
        self.assertRegex(
            result.stdout,
            r"\n\[OK\] Inspected fixture:latest; multi-platform pin reference shown above\n$",
        )
        self.assertNotIn("\nMedia type:", result.stdout)

    def write_builder_fixture(self):
        docker = self.root / "bin/docker"

        docker.write_text("""#!/bin/sh
case "$*" in
    'buildx version') exit 0 ;;
    'buildx inspect --bootstrap')
        printf 'Name: fixture\\nDriver: docker\\nUnrelated: ignored\\n'
        printf 'Name: first-node\\nPlatforms: linux/amd64, linux/arm64\\n'
        printf 'Name: second-node\\nDriver: ignored\\nPlatforms: linux/s390x\\n'
        if [ "${BUILDER_EXIT:-0}" != 0 ]; then
            echo 'fixture builder unavailable' >&2
            exit "$BUILDER_EXIT"
        fi
        ;;
    *) echo "Unexpected Docker command: $*" >&2; exit 64 ;;
esac
""")
        docker.chmod(0o755)

    def test_builder_platforms_keep_first_fields_and_color_policy(self):
        self.write_builder_fixture()

        expected = (
            "  Buildx builder\n  Current builder and first node\n\n"
            "  Name:       fixture\n  Driver:     docker\n"
            "  Platforms:  linux/amd64, linux/arm64\n\n"
            "  Field descriptions\n"
            "    Name       Current buildx builder.\n"
            "    Driver     Backend used to run the builder.\n"
            "    Platforms  Build targets reported for the first builder node.\n"
        )

        for color, no_color, native_color, progress, colored in (
            ("never", "", "", "never", False),
            ("always", "", "", "never", True),
            ("always", "1", "", "never", False),
            ("never", "", "always", "never", True),
            ("always", "", "never", "never", False),
            ("never", "1", "always", "never", False),
            ("never", "", "", "always", False),
            ("always", "", "", "always", True),
        ):
            with self.subTest(color=color, no_color=no_color, native_color=native_color):
                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                    COLOR=color, NO_COLOR=no_color, PROGRESS=progress,
                )

                environment.pop("NATIVE_COLOR", None)

                if native_color:
                    environment["NATIVE_COLOR"] = native_color

                result = subprocess.run(
                    ["bash", "scripts/docker/docker-images.sh", "platforms"], cwd=self.root,
                    env=environment, capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), expected)
                self.assertEqual("\x1b[34mName:\x1b[0m" in result.stdout, colored)
                self.assertIn("[OK]", result.stderr)

    def test_builder_platforms_propagate_docker_and_formatter_failures(self):
        self.write_builder_fixture()

        for command, status, message in (
            ("docker", 7, "fixture builder unavailable"),
            ("awk", 9, "fixture formatter failed"),
        ):
            with self.subTest(command=command):
                if command == "awk":
                    awk = self.root / "bin/awk"

                    awk.write_text("#!/bin/sh\necho 'fixture formatter failed' >&2\nexit 9\n")
                    awk.chmod(0o755)

                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                    COLOR="never", NO_COLOR="1", PROGRESS="never",
                    BUILDER_EXIT=str(status if command == "docker" else 0),
                )

                result = subprocess.run(
                    ["bash", "scripts/docker/docker-images.sh", "platforms"], cwd=self.root,
                    env=environment, capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn(message, result.stderr)
                self.assertIn(f"[FAIL] Inspect buildx builder platforms (exit {status})", result.stderr)
                self.assertNotIn("[OK]", result.stderr)
                self.assertNotIn("Field descriptions", result.stdout)

                if command == "docker":
                    self.assertIn("Name:       fixture", result.stdout)

    def test_builder_platforms_make_failure_does_not_claim_success(self):
        self.write_builder_fixture()

        result = self.make(
            "docker-builder-platforms", "INSIDE_DOCKER_CONTAINER=0",
            "INSIDE_CONTAINER_RUNTIME=0", BUILDER_EXIT="7",
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fixture builder unavailable", result.stderr)
        self.assertNotIn("[OK]", result.stderr)
        self.assertNotIn("Field descriptions", result.stdout)

    def test_image_digest_color_keeps_pin_copyable(self):
        jq = self.root / "bin/jq"

        jq.write_text('#!/bin/sh\nexec /usr/bin/jq "$@"\n')
        jq.chmod(0o755)

        arguments = ("INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0", "IMAGE=fixture:latest")

        plain = self.make("docker-image-digest", *arguments, COLOR="never")

        self.assertEqual(plain.returncode, 0, plain.stderr)

        pin = "    FROM fixture:latest@sha256:fixture\n"

        self.assertIn(pin, plain.stdout)

        for color, no_color, expected in (
            ("always", "", True), ("never", "", False),
            ("always", "1", False), ("auto", "", False),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = self.make("docker-image-digest", *arguments, COLOR=color, NO_COLOR=no_color, TERM="xterm")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[34mDigest:\x1b[0m" in result.stdout, expected)
                self.assertEqual("\x1b[1;34mPin reference:\x1b[0m" in result.stdout, expected)
                self.assertIn(pin, result.stdout)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), plain.stdout)

        for term, no_color, expected in (("xterm", "", True), ("dumb", "", False), ("xterm", "1", False)):
            with self.subTest(term=term, no_color=no_color):
                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", CALLS=str(self.calls),
                    COLOR="auto", NO_COLOR=no_color, TERM=term, PROGRESS="never",
                )

                environment.pop("NATIVE_COLOR", None)

                master, slave = pty.openpty()

                try:
                    result = subprocess.run(
                        ["bash", "scripts/make/make.sh", "APPLICATION_CONFIG=fixture.json",
                         "INSIDE_DOCKER_CONTAINER=0", "INSIDE_CONTAINER_RUNTIME=0",
                         "docker-image-digest", "IMAGE=fixture:latest"],
                        cwd=self.root, env=environment, stdout=slave, stderr=subprocess.PIPE, check=False,
                    )

                    os.close(slave)
                    slave = -1

                    output = os.read(master, 65536).decode().replace("\r\n", "\n")
                finally:
                    os.close(master)

                    if slave != -1:
                        os.close(slave)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[34mDigest:\x1b[0m" in output, expected)
                self.assertIn(pin, output)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", output), plain.stdout)

        for overrides, expected in (
            ({"COLOR": "always"}, True), ({"COLOR": "always", "NO_COLOR": "1"}, False),
            ({"COLOR": "always", "NATIVE_COLOR": "never"}, False),
            ({"COLOR": "never", "NATIVE_COLOR": "always"}, True),
        ):
            with self.subTest(direct=overrides):
                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", CALLS=str(self.calls),
                    IMAGE="fixture:latest", COLOR="never", NO_COLOR="", PROGRESS="never",
                )

                environment.pop("NATIVE_COLOR", None)

                environment.update(overrides)

                result = subprocess.run(
                    ["bash", "scripts/docker/docker-images.sh", "digest"], cwd=self.root, env=environment,
                    capture_output=True, text=True, check=False,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[34mDigest:\x1b[0m" in result.stdout, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), plain.stdout + "\n")

        failed = self.make("docker-image-digest", *arguments, COLOR="always", DOCKER_FAIL="1")

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("fixture registry unavailable", failed.stderr)
        self.assertNotIn("Pin reference:", failed.stdout)
        self.assertNotIn("[OK]", failed.stderr)

    def test_sonar_paths_are_relative_and_source_reports_remain_unchanged(self):
        originals = (self.clover.read_bytes(), self.junit.read_bytes())

        result = self.make("prepare-sonar-reports")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn('name="src/Example.php"', (self.root / "build/sonar/clover.xml").read_text())
        self.assertIn('file="tests/ExampleTest.php"', (self.root / "build/sonar/junit.xml").read_text())
        self.assertEqual((self.clover.read_bytes(), self.junit.read_bytes()), originals)
        self.assertIn("build/sonar/clover.xml and build/sonar/junit.xml", result.stderr)
        self.assertIn("no upload was performed", result.stderr)
        self.assertEqual(result.stderr.count("[OK]"), 1)
        self.assertEqual(list((self.root / "build/sonar").glob(".prepare-*")), [])

    def test_missing_reports_and_conversion_failures_do_not_claim_creation(self):
        self.junit.unlink()

        result = self.make("prepare-sonar-reports")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing or empty: build/logs/junit.xml", result.stderr)
        self.assertNotIn("[OK]", result.stderr)
        self.assertFalse((self.root / "build/sonar").exists())

        self.junit.write_text("")

        result = self.make("prepare-sonar-reports")

        self.assertNotEqual(result.returncode, 0)

        self.junit.write_text("<testsuites/>")

        output = self.root / "build/sonar"

        output.mkdir()

        for name in ("clover.xml", "junit.xml"):
            (output / name).write_text("existing")

        sed = self.root / "bin/sed"

        sed.write_text("""#!/bin/sh
case "$*" in
    *junit.xml*) echo 'native conversion failure' >&2; exit 7 ;;
    *) exec /bin/sed "$@" ;;
esac
""")
        sed.chmod(0o755)

        result = self.make("prepare-sonar-reports")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("native conversion failure", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

        for name in ("clover.xml", "junit.xml"):
            self.assertEqual((output / name).read_text(), "existing")

        self.assertEqual(list(output.glob(".prepare-*")), [])

    def test_generated_coveralls_payload_does_not_mean_upload_success(self):
        result = self.make("report-coveralls")

        self.assertEqual(result.returncode, 0)
        self.assertIn("Finish submitting. status: 200 OK", result.stdout)
        self.assertIn("[OK] Coveralls client completed; consult native HTTP status for upload confirmation", result.stderr)

        result = self.make("report-coveralls", UPLOAD_FAIL="1")

        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.root / "build/logs/coveralls-upload.json").is_file())
        self.assertIn("Dump submitting json file:", result.stdout)
        self.assertIn("422 Unprocessable Entity", result.stderr)
        self.assertIn("[FAIL] Submit coverage to Coveralls", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

    def test_phploc_console_color_preserves_report_and_failures(self):
        plain = self.make("phploc", COLOR="never", PHPLOC_SAMPLE="1")

        self.assertEqual(plain.returncode, 0, plain.stderr)

        report = (self.root / "build/phploc.json").read_bytes()

        for color, no_color, expected in (
            ("always", "", True), ("never", "", False),
            ("always", "1", False), ("auto", "", False),
        ):
            with self.subTest(color=color, no_color=no_color):
                result = self.make("phploc", COLOR=color, NO_COLOR=no_color, TERM="xterm", PHPLOC_SAMPLE="1")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[1;34mSize\x1b[0m" in result.stdout, expected)

                for heading in ("Cyclomatic Complexity", "Dependencies", "Structure"):
                    self.assertEqual(f"\x1b[1;34m{heading}\x1b[0m" in result.stdout, expected)

                self.assertEqual("\x1b[34m12 (28.57%)\x1b[0m" in result.stdout, expected)
                self.assertEqual("\x1b[34m3.51\x1b[0m" in result.stdout, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", result.stdout), plain.stdout)
                self.assertEqual((self.root / "build/phploc.json").read_bytes(), report)

        for term, no_color, expected in (("xterm", "", True), ("dumb", "", False), ("xterm", "1", False)):
            with self.subTest(term=term, no_color=no_color):
                environment = dict(
                    os.environ, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", CALLS=str(self.calls),
                    COLOR="auto", NO_COLOR=no_color, TERM=term, PHPLOC_SAMPLE="1",
                    FAIL_COMMAND="", NVM_DIR=str(self.root / "missing-nvm"),
                )

                environment.pop("NATIVE_COLOR", None)

                master, slave = pty.openpty()

                try:
                    result = subprocess.run(
                        ["bash", "scripts/make/make.sh", "APPLICATION_CONFIG=fixture.json",
                         "INSIDE_DOCKER_CONTAINER=1", "phploc"],
                        cwd=self.root, env=environment, stdout=slave, stderr=subprocess.PIPE, check=False,
                    )

                    os.close(slave)
                    slave = -1

                    output = os.read(master, 65536).decode().replace("\r\n", "\n")
                finally:
                    os.close(master)

                    if slave != -1:
                        os.close(slave)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("\x1b[1;34mSize\x1b[0m" in output, expected)
                self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", output), plain.stdout)
                self.assertEqual((self.root / "build/phploc.json").read_bytes(), report)

        result = self.make("phploc", COLOR="always", FAIL_COMMAND="php")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("native failure diagnostic", result.stderr)
        self.assertNotIn("[INFO] JSON report:", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

        awk = self.root / "bin/awk"

        awk.write_text("#!/bin/sh\necho 'formatter failure' >&2\nexit 7\n")
        awk.chmod(0o755)

        result = self.make("phploc", COLOR="always", PHPLOC_SAMPLE="1")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("formatter failure", result.stderr)
        self.assertNotIn("[INFO] JSON report:", result.stderr)

    def test_phploc_disables_xdebug_without_hiding_php_errors(self):
        for color in ("always", "never"):
            with self.subTest(color=color):
                result = self.make(
                    "phploc", COLOR=color, XDEBUG_MODE="debug", CHECK_VERSION_XDEBUG="1", PHPLOC_SAMPLE="1",
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("Xdebug:", result.stderr)
                self.assertIn("Lines of Code", result.stdout)
                self.assertIn("[INFO] JSON report:", re.sub(r"\x1b\[[0-9;]*m", "", result.stderr))

                result = self.make(
                    "phploc", COLOR=color, XDEBUG_MODE="debug", CHECK_VERSION_XDEBUG="1", FAIL_COMMAND="php",
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Xdebug:", result.stderr)
                self.assertIn("native failure diagnostic", result.stderr)
                self.assertNotIn("[INFO] JSON report:", result.stderr)
                self.assertNotIn("[OK]", result.stderr)

    def test_phploc_path_is_shown_only_after_generator_success(self):
        result = self.make("phploc")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / "build/phploc.json").is_file())
        self.assertIn("[INFO] JSON report: build/phploc.json", result.stderr)

        result = self.make("phploc", FAIL_COMMAND="php")

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("[INFO] JSON report:", result.stderr)
        self.assertNotIn("[OK]", result.stderr)

        report = self.root / "build/phploc.json"

        for empty in (False, True):
            if report.exists():
                report.unlink()

            if empty:
                report.touch()

            result = self.make("phploc", OMIT_REPORTS="1")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Required generated report is missing or empty: build/phploc.json", result.stderr)
            self.assertNotIn("[INFO] JSON report:", result.stderr)
            self.assertNotIn("[OK]", result.stderr)

    def test_report_preparation_dry_run_changes_nothing(self):
        result = self.make("--dry-run", "prepare-sonar-reports")

        self.assertEqual(result.returncode, 0)
        self.assertFalse((self.root / "build/sonar").exists())
        self.assertNotIn("[OK]", result.stderr)


if __name__ == "__main__":
    unittest.main()
