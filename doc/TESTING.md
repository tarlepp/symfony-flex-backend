# What is this?

<a id="what-is-this"></a>

This document contains basic information how you can run tests within this
application.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Testing](#testing)
      * [Selecting validation](#selecting-validation)
      * [Comparing Make commands](#comparing-make-commands)
      * [Command output contracts](#command-output-contracts)
      * [Commands to run tests](#commands-to-run-tests)
      * [Own environment for testing](#own-environment-for-testing)
    * [Metrics](#metrics)
    * [PhpStorm](#phpstorm)

## Testing [ᐞ](#table-of-contents)

<a id="testing"></a>

Project contains bunch of tests _(E2E, Functional, Integration, Unit)_ tests
itself relies to PHPUnit library.

* [PHPUnit](https://phpunit.de/)

Run the project's Composer-installed PHPUnit runner with `phpunit` inside the
PHP development container.

Do not use Symfony's `bin/phpunit` entry point, which does not exist in this
project.

E2E tests extending `App\Tests\E2E\TestCase\WebTestCase` should use
`self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response)` with
the appropriate `Symfony\Component\HttpFoundation\Response::HTTP_*` constant.
The helper checks the explicitly supplied response and includes its status,
headers, and body on failure. An optional third argument adds custom context,
such as the request payload; callers do not need to format the response again.
Use HTTP status constants in test setup, assertions, and data providers,
including exception codes that explicitly represent HTTP statuses. Keep literal
values when independently testing a serialized response or when an exception
code is not an HTTP status. Use
`Symfony\Component\HttpFoundation\Request::METHOD_*` constants for HTTP methods
in request setup, client calls, and data providers. Keep literals that are not
HTTP methods or independently verify a serialized contract.

Use `App\Enum\Role` values for known application roles in test setup where the
exact backing string is not the subject of the test. Keep explicit role strings
when verifying public values, serialized input or output, or role hierarchy
expectations independently from the enum.

For other test setup, use constants belonging to the API under test when they
represent the intended value, such as `SearchTermInterface::OPERAND_OR` for a
search operand or `JsonEncoder::FORMAT` for Symfony serializer input. Preserve
literal expected values and serialized inputs when they verify a contract
independently; do not substitute unrelated constants merely because their values
match.

Name a data provider used by one test with the `dataProvider` prefix followed by
the test method name, for example `dataProviderTestThatDecodeWorksLikeExpected`
for `testThatDecodeWorksLikeExpected`. For a provider shared by multiple tests,
use a name that describes their common data or behavior, such as
`dataProviderValidUsers`, and document the test methods sharing it in the
provider's docblock as a list, including inherited or overridden uses. Declare
providers as public static methods. Group them at the end of the test class,
after tests, lifecycle methods, and other helpers. When renaming one, update its
`#[DataProvider(...)]` references, direct calls, and inherited consumers together.

PHPUnit is configured with `failOnDeprecation="true"`. Reported deprecations,
including those from dependencies, produce a nonzero exit code locally and fail
the CI test job even when all assertions pass. Deprecation details remain
visible in the test output.

### Selecting validation [ᐞ](#table-of-contents)

<a id="selecting-validation"></a>

Choose checks by the behavior affected, including callers and generated outputs,
rather than running PHPUnit for every AI task. These rules apply during
iteration, at handoff, and before commit. They govern local validation; they do
not disable or change required GitHub CI checks.

Use the complete task diff from its original baseline, including new files, not
just the last repair or latest commit. Exclude unrelated pre-existing work.
Apply the [shared selection rules](../.github/skills/shared-guidance.md#running-and-validating-changes):
skill checklists are conditional, changed Markdown must be linted, and checks
with unchanged inputs need not be repeated during one agent's work. Independent
verification must still obtain its own scoped evidence.

* **Documentation only:** for Markdown, AI instructions, skill text, comments,
  or non-executable examples, run `make lint-markdown` and `make check-skills`
  when Markdown changes. Check examples, links, and claims for accuracy.
  Documentation changes alone do not require PHPUnit, PHP static analysis,
  report producers, or running commands described by a skill. Use relevant
  syntax and style checks for code comments. Metadata that tools execute is not
  a comments-only change.
* **Application behavior:** for PHP logic, API contracts, validation,
  authentication, serialization, or persistence changes, add or update tests at
  the affected boundary and run the smallest relevant class or directory. Run
  relevant PHP quality checks and expand to the broader application suite in
  [AGENTS.md](../AGENTS.md#testing-and-validation) for cross-cutting changes, shared
  infrastructure, or uncertain regression impact.
* **PHP style:** source/test edits need `make phpcs`, `make ecs` and
  `make phpinsights` from the repository root on the Docker host with the PHP
  development service running. These are distinct checks: ECS does not enforce
  every CodeSniffer rule, and PHP Insights requires a style score of 100. Keep PHP
  lines within 120 characters, including command option declarations and
  embedded fixture strings. Passing PHPUnit, ECS, PHPStan or Psalm alone does
  not establish that the other selected CI style gates pass.
* **Tests only:** run changed tests and affected consumers of shared fixtures,
  test helpers, or bootstrap code, plus relevant PHP quality checks. Changes to
  PHPUnit configuration, suite discovery, coverage configuration, or test
  runners require exercising those contracts, not only one passing test.
* **Workflows and artifacts:** use workflow-aware, composite-action, and shell
  validation as applicable. Trigger, permission, runner, action-pin, or
  documentation changes alone do not require local PHPUnit. Changes to test
  execution, coverage, report generation, or report paths require exercising the
  affected producer and checking its actual outputs. A targeted test cannot
  prove full-suite discovery or complete coverage artifact generation. Preserve
  failed-run diagnostics and distinguish local checks from hosted workflow
  execution.
* **Configuration and database:** run the relevant configuration/container lint
  and tests that exercise affected wiring or environment resolution. Entity or
  migration changes also require schema/migration validation and relevant
  database tests. Executable configuration is not documentation-only, even when
  no PHP source changes.
* **Dependencies, runtime, and containers:** follow the matching dependency,
  PHP-runtime, or Docker skill. Application package or runtime changes need
  affected application tests and broader coverage where compatibility is
  cross-cutting. Tool-only dependencies or image-pin helper changes need the
  affected tool checks; do not run PHPUnit unless application or test-runtime
  behavior is affected. Validate Compose and image builds when relevant.
* **Scripts and other tooling:** run the affected tool's syntax, lint, and
  regression checks. A documentation checker or shell helper change does not
  require PHPUnit unless it changes application/test execution. Skill-bundled
  executable scripts follow this rule, not the skill-text exemption.

For mixed changes, combine the relevant checks for the entire changeset;
documentation edits do not exempt accompanying behavioral changes. Inspect the
diff before deciding that a change is non-behavioral. When impact is unclear,
trace callers and expand validation rather than assuming no tests are needed.
Rerun affected checks after the final edit; earlier passing results only cover
the content tested then.

For example, `config/services.yaml` needs Symfony YAML/wiring checks and
affected application tests even when no PHP file changed; a workflow YAML file
needs `make lint-workflows`, not `make lint-yaml`. An ECS/PHPStan/Psalm
configuration-only edit needs the affected analyzer, not PHPUnit. A shell helper
needs syntax checks, ShellCheck, and its regression suite, not PHP static
analysis. Run ShellCheck for every added or changed Bash/POSIX shell script,
including entrypoints, sourced helpers, and tests. `make lint-workflows` discovers
all tracked and non-ignored untracked `*.sh` files and checks them with its pinned
ShellCheck; deleted files are excluded. Fish scripts use Fish validation instead.
Every `*.sh` change selects this blocking CI check. Container and dependency
changes can invalidate several categories at once. The [CI selection table](GITHUB_WORKFLOWS.md#choosing-the-validation-path)
documents the conservative automated counterpart; local checks can be more
focused with caller/behavior evidence. Unknown impact expands validation.

For CI-equivalent repository-wide shell and workflow validation, run from the
repository root on the Docker host with the PHP development service running, or
inside that container:

```bash
make lint-workflows
```

For focused diagnostics, the development image provides Debian's ShellCheck.
From the repository root on the Docker host with the PHP development service
running, lint a specific script directly:

```bash
docker compose exec -T php shellcheck scripts/checks/download-workflow-validator.sh
```

Replace the example path with each changed shell script. Rebuild and recreate the
development service after the image changes before relying on the installed tool;
this can run the development entrypoint and its initialization steps. The
workflow validator downloads its own pinned ShellCheck release, which can differ
from the Debian package and produce different diagnostics. Focused diagnostics
do not replace `make lint-workflows`.

To run ShellCheck from an interactive shell, enter the PHP development container
from the repository root on the Docker host:

```bash
make bash
```

Then run from the repository root inside the container:

```bash
shellcheck scripts/checks/download-workflow-validator.sh
```

At handoff, state which checks ran, their results, and why PHPUnit was not
applicable or could not run. Missing containers, dependencies, credentials, or
services are blockers, not exemptions: do not claim blocked checks passed. Use
the development container for PHP tooling and the documented command for each
other check; do not replace a required runtime check with a YAML parse.

### Comparing Make commands [ᐞ](#table-of-contents)

<a id="comparing-make-commands"></a>

Before editing the Makefile or code that may change a target's behavior, list
the exact Make invocations affected. Follow the changed recipe, helper, or
configuration to its Make callers, including targets reached through shared
wrappers. Note why each command is affected, which inputs it needs, and whether
it is safe to run. This comparison complements scoped validation; it does not
require running every target listed in help.

**Command inventory.** If the change affects names, descriptions, groups,
execution labels, or risk markers, snapshot the full help inventory. From the
repository root on the Docker host, before editing:

```bash
make_comparison=$(mktemp -d) &&
  make help GROUP=all COLOR=never > "$make_comparison/help.before"
```

After the final edit, from the same directory and Bash session, with both help
commands succeeding:

```bash
make help GROUP=all COLOR=never > "$make_comparison/help.after" &&
  diff -u "$make_comparison/help.before" "$make_comparison/help.after"
```

This needs no running containers. `diff` exits with status `1` when it finds
differences. Identical help only means the displayed inventory did not change.

**Command behavior.** Run each affected safe command before editing and after
the final edit, using the same arguments, fixtures, and execution context unless
that context is the change under test. Record the baseline revision and both
outcomes: exit status, relevant stdout and stderr, and artifacts that are part of
the command contract. Keep captures outside the checkout and redact secrets
before sharing. Compare meaningful differences, not timing or temporary paths.
Use the project's container routing for live checks and existing offline
fixtures for side-effecting or destructive targets. A dry run can show routing or
recipe expansion but does not validate normal execution. Recursive Make recipes
can still run under `make -n`, so do not treat it as a sandbox.

At handoff, list each affected command (or fixture that covers it), the before
and after outcomes, and whether the difference was expected, unchanged, or
blocked. A newly added or removed target may be absent on one side. If the
baseline was not captured or a prerequisite is missing, report that gap rather
than claiming a comparison. Do not switch a dirty checkout or create another
worktree or clone just to recover the baseline without approval.

### Command output contracts [ᐞ](#table-of-contents)

<a id="command-output-contracts"></a>

For changes spanning shared Make/script output, run the consolidated offline
regression target from the repository root on the Docker host, with the PHP
development service already running:

```bash
make test-command-output
```

It covers shared colors and streams, filtered Make errors, blocking and
informational check policies, quality/setup mutations, lifecycle cancellation,
information/report output, expected-negative scenarios, and host/CI forwarding.
The suites use temporary fixtures and mocked Docker/registry/upload operations.
They do not replace PHPUnit or verify live service health or real uploads. Use
focused suites while iterating; run the consolidated target when changing the
shared output contract. The [command reference](COMMANDS.md#makefile) lists the
focused Make/output, checker and CI/Docker workflow targets. When adding
Docker-helper test scenarios or groups, update `DOCKER_IMAGE_TEST_GROUPS` in
`scripts/output/tests/command-output-test.py` and run this target, not only
`make test-docker-images`. CI selects these consumer checks for changes to
either the helper or its regression suite. A failing baseline check remains a
blocker to a green CI result; do not report the changeset as CI-ready while that
failure remains unresolved. See [output contract regressions](../scripts/README.md#output-contract-regressions)
for color controls, multiple-goal behavior, troubleshooting, and coverage
limits.

The `Test development tooling contracts` step in [the main CI workflow](../.github/workflows/main.yml)
also runs `make test-workflow-tool-updates`, which is not part of
`make test-command-output`. If a change affects the Action/tool update checker,
its output wrapper, or their fixture paths, run the [standalone regression suite](../scripts/README.md#github-actions-update-checker).

Keep dependency-maintenance fixtures independent of the currently pinned real
release. Use synthetic tags, commits and generated checksums for comparisons and
upgrade scenarios. When checking a live pin or cache key, read the owning
manifest or assert its required shape instead of duplicating its current value.
Do not remove immutable-pin, checksum, platform or failure assertions merely to
avoid version coupling. Production tools remain pinned; synthetic fixture
versions are intentional, not stale dependencies to upgrade.

The [metadata-only validator scenarios](../scripts/README.md#github-workflow-validator)
exercise discovery and validation against one shared JSON manifest using real
archives and SHA-256 checks. They cover both platform selections and prove a
release transition needs no executable script edits. Upstream lookups, downloads
and validator executables are fixtures; these tests do not verify real releases
or native execution on the emulated architecture.

Streaming fixtures must prove output arrives while the child is still running,
then terminate their isolated process group with SIGTERM and bounded cleanup.
Background runners can inherit ignored SIGINT, which survives `exec` and can
make SIGINT-based teardown hang despite correct streaming. Cover that inherited
disposition explicitly; test Ctrl-C behavior separately with a controlled signal
environment. Kill remaining fixture descendants even if the group leader has
exited, since they can keep captured pipes open. Do not mask these failures by
increasing timeouts or retrying the suite.

### Commands to run tests [ᐞ](#table-of-contents)

<a id="commands-to-run-tests"></a>

You can run tests by simply by following command(s):

```bash
make run-tests                # Runs all tests via phpunit (Uses phpdbg if that
                              # is installed)
make run-tests-php            # Runs all tests via phpunit (pure PHP)
make run-tests-phpdbg         # Runs all tests via phpunit (phpdbg)
```

All of those above commands will run whole test suite, so it might take some
time to run those all.

If you just want to run a single test or all tests in a specified directory, run
`phpunit` directly from a shell inside the PHP development container, not on the
host machine:

From the repository root on the host, open the container shell with:

```bash
make bash
# Or, for a Fish shell:
make fish
```

If the containers are stopped, run `make start` on the host first, then open the
container shell from a second host terminal. An IDE Dev Container terminal is
already inside the container.

Then run the tests from the repository root inside the container:

```bash
# Just this single test class
phpunit tests/Integration/Controller/v1/User/UserControllerTest.php

# All tests in this directory
phpunit tests/Integration/Controller/
```

Use just `phpunit` inside the container; no explicit path is needed. The
development `Dockerfile` adds `/app/vendor/bin` to `PATH`, so this command
resolves to the project's Composer-installed runner, not a separate global
installation.

### Own environment for testing [ᐞ](#table-of-contents)

<a id="own-environment-for-testing"></a>

To override test environment variables locally, create `.env.test.local`.
Symfony loads `.env.test.local` after `.env.test`; the root `.env` file lists
the loading order, and Git ignores `.env.*.local` files.

The test database settings come from the JSON file selected by
`APPLICATION_CONFIG` in `.env.test`. To use a different test database, create a
local test configuration file and point `APPLICATION_CONFIG` to it from
`.env.test.local` rather than editing the tracked defaults.

See the [custom configuration guide](CUSTOM_CONFIGURATION.md) for details.

## Metrics [ᐞ](#table-of-contents)

<a id="metrics"></a>

Project also contains [PhpMetrics](https://github.com/phpmetrics/phpmetrics) to
make some analyze of your code. The command runs tests to generate JUnit results
if `build/logs/junit.xml` is missing, using Xdebug coverage mode without step
debugging. You can run this by following command:

```bash
make phpmetrics
```

And after that open `build/phpmetrics/index.html` with your favorite browser.

CI requires nonempty Clover (`build/logs/clover.xml`), JUnit
(`build/logs/junit.xml`), HTML coverage (`build/report/index.html`), and
PhpMetrics (`build/phpmetrics/index.html`) reports. It retains these artifacts,
plus Psalm and PHPLoc reports, for 14 days under their existing artifact names.
After a test failure, CI still uploads available reports without changing the
test result. PhpMetrics runs only when JUnit is present, nonempty, and contains
test suites, preventing its Make target from rerunning tests for missing input.

## PhpStorm [ᐞ](#table-of-contents)

<a id="phpstorm"></a>

Also note that you can run tests directly from your IDE (PhpStorm) - if you're
using that you should read [PhpStorm](PHPSTORM.md) documentation.

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
