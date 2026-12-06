# What is this?

<a id="what-is-this"></a>

This document contains all custom commands that you can use within this
application during development stage.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Commands](#commands)
      * [Makefile](#makefile)
      * [Symfony Flex recipes](#symfony-flex-recipes)
      * [Symfony console](#symfony-console)
      * [Custom commands](#custom-commands)
        * [check-dependencies](#check-dependencies)
        * [user:management](#usermanagement)
        * [api-key:management](#api-keymanagement)
        * [utils:create-date-dimension-entities](#utilscreate-date-dimension-entities)

## Commands [ᐞ](#table-of-contents)

<a id="commands"></a>

From the repository root on the Docker host, start development in the foreground
to see live container logs:

```bash
make start
```

Alternatively, start in the background without streaming container logs:

```bash
make daemon
```

After `make daemon`, use this host command to follow the logs:

```bash
make logs
```

Run non-`[HOST]` Make targets directly inside the PHP development container, or
invoke them from the Docker host to forward them to that container. Targets
marked `[HOST]`, including Docker lifecycle and image-management commands, must
run on the host. Both contexts use the repository root.

List commands grouped by purpose from the repository root on the Docker host:

```bash
make help
```

Help follows the development workflow, from Docker lifecycle and setup through
tests, checks, reports, and Docker image maintenance. Both full and filtered help
list routine commands first, followed by overwrite and destructive commands in
each group. Each group heading shows its `GROUP` filter. In both views and shell
completion, `[HOST]` marks host-only entries. Registration order groups related
commands at each risk level, including Python checks and PHP linting and
analysis. Each section sizes its target column independently. Descriptions align
within each displayed section and wrap at 100 columns when possible; a single
long word or target name can exceed that width. Shell completion descriptions
remain unwrapped.

For an 80-column layout, show each target and its markers above its description.
Run from the repository root on the Docker host or in the PHP development
container:

```bash
make help HELP_COMPACT=1
make help GROUP=docker HELP_COMPACT=1
```

Descriptions wrap at word boundaries; exceptionally long words or target names
can exceed 80 columns. `HELP_COMPACT=0` selects the default layout.

Filter from the same host working directory without requiring running containers:

```bash
bash scripts/make/make.sh help GROUP=quality
bash scripts/make/make.sh help GROUP=docker COLOR=never
```

`GROUP=all` is the default; other groups are `information`, `tests`, `quality`,
`checks`, `reports`, `setup`, `lifecycle`, and `docker`. Invalid groups fail
explicitly and list supported choices.

For target changes, see [Make comparison][] for help snapshots and before-and-after
checks.

[Make comparison]: TESTING.md#comparing-make-commands

Target metadata and recipes are grouped in the matching files under
`scripts/make/targets/`. Help groups by purpose and risk, then follows
registration order within each risk level. Before dispatch, the Makefile reads
each fragment to register targets; after routing, it reads them again to define
recipes. Keep both sections aligned when adding commands.

Preview CI change selection from the repository root on the Docker host with the
PHP development service running:

```bash
make ci-detect-changes COLOR=always
make ci-detect-changes BASE_SHA=master HEAD_SHA=HEAD COLOR=always
```

Defaults compare `HEAD^...HEAD`; `EVENT_NAME=push` uses a two-dot comparison.
This only previews selection for committed changes, without running checks.
Labels describe eligible checks; actual execution depends on the CI event and
prerequisites. Docker image builds/scans and image pin/update checks are
separate categories. `NO_COLOR=1` disables colors even with `COLOR=always`.

Display installed development tool versions from the repository root on the
Docker host with the PHP development service running:

```bash
bash scripts/make/make.sh tool-versions
```

From the Docker host, this Make target first reports Docker client/Engine,
Compose, nginx, and MariaDB versions, then inspects the PHP development
container. Direct invocation inside PHP cannot inspect sibling containers. The
host stack phase uses the shared `[RUN]`/`[OK]`/`[FAIL]` wrapper and color
policy, with a blank line before the PHP inventory phase.

The full application platform also includes **nginx** (web server) and
**MariaDB** (database), orchestrated by **Docker Engine** and **Docker
Compose**. These versions are collected host-side by `make tool-versions`, not
by the PHP-container inventory. Stopped nginx/MariaDB services are identified
explicitly and are never started. Failed version queries fail the command. From
the repository root on the Docker host, inspect the host tooling and
already-running development services separately:

```bash
docker version
docker compose version
docker compose exec -T nginx nginx -v
docker compose exec -T mariadb mariadbd --version
```

`docker version` distinguishes the CLI client from the daemon/server. The
service commands report installed binaries in the selected containers; they do
not start services or connect to the database. A stopped service causes `exec`
to fail; do not substitute a configured image tag for an observed version.
Adminer and Dozzle are supporting development interfaces rather than the API's
core web-server/database platform.

For already-running local production services, use the production Compose
selection from the repository root on the Docker host:

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec -T nginx nginx -v
docker compose -f compose.yaml -f compose.prod.yaml exec -T mariadb \
    mariadbd --version
```

For the same grouped stack summary against local production, run on the host:

```bash
make tool-versions-stack-production
```

For an already-running local production deployment built with this script, run
from the repository root on the Docker host:

```bash
make tool-versions-production
```

These targets are host-only and always use `compose.yaml` plus
`compose.prod.yaml`, including under CI. The PHP target checks the running
service, then executes the script directly in `/app` with shared color settings;
it does not invoke Make inside production. The stack target notes stopped nginx
or MariaDB services and preserves failures from Docker and version queries.
Neither target starts, recreates or stops services.

For direct diagnostics from the repository root on the Docker host:

```bash
bash scripts/reports/tool-versions.sh --stack \
    docker compose -f compose.yaml -f compose.prod.yaml
docker compose -f compose.yaml -f compose.prod.yaml exec -T -w /app php \
    bash scripts/reports/tool-versions.sh --production
```

For another production deployment, execute
`bash scripts/reports/tool-versions.sh --production` from its `/app` directory inside
the actual PHP container. This mode reports PHP, all loaded PHP extensions, and
installed direct production dependencies with descriptions. It requires only
Bash, PHP, jq, and standard shell utilities, not Python, Node.js, Make,
Composer, or PHPUnit. It does not initialize Symfony, install packages, run
migrations, or alter services. Missing or malformed installed metadata fails the
command.

`--production` selects the report scope; it does not transform or authenticate
the environment. Setting `APP_ENV=prod` in a development container is not a
production inventory. Inspect the deployed container to obtain its versions. An
older production image must include the updated script before using it. Compose
selection alone does not prove the services use production images.

For the purpose and basic usage of Fish, fzf, thefuck, and other bundled
utilities, see [bundled development tools](DEVELOPMENT.md#bundled-development-tools).

The inventory includes PHP, Symfony, PHPUnit, Composer, PHP development tools
and analyzer plugins, Python/pip and installed Python packages, Node.js/pnpm/nvm
and global pnpm packages, shell utilities, and optional security/workflow tools
on the container's `PATH`. PHP tool versions come from installed Composer
metadata, not dependency constraints or lock files. Missing optional tools and
uninstalled tool directories are identified explicitly; failed version commands
or malformed installed metadata still fail the target. OS/distribution, CPU
architecture, PHP CLI, PHP-FPM, and the installed Symfony framework version
appear first under platform versions in both modes. Development also includes
Node.js and Python; Composer is under Tooling. PHP runtime extensions and
debugging follow, before project dependencies. Project main dependencies lists
installed packages declared in the root `require` section, with their versions
and short descriptions from Composer metadata. Development-only and transitive
packages are excluded from that section. Installed PHP development packages
separates root `require-dev` packages (including PHPUnit) from isolated
`tools/*/composer.json` packages. Both groups use installed metadata rather than
manifest constraints; isolated tools retain their purpose-based subgroups. PHP
development packages, Python/Node.js tooling, shell utilities, and
security/workflow validators share one top-level `Tooling` section. Its area
headings are indented two spaces, entries four spaces, and nested package
inventories six spaces. Isolated PHP tool purpose headings and packages use six
and eight spaces respectively. All section and subgroup headings use blue.
Installed entries use green for the entire row, including runtime details and
Python/pnpm package inventories; missing entries use yellow. Shared
`COLOR=always`, `COLOR=never`, and `NO_COLOR=1` controls apply; `NO_COLOR` takes
precedence. Version queries disable Xdebug modes only within this command to
avoid debugger connection messages. The installed Xdebug version remains listed.
Version-query stderr omits deprecation-channel log records (text or JSON) and
informational command hints, regardless of the package or command named. Other
warnings, errors, and failing exit statuses remain visible.

The command loads an existing nvm installation when noninteractive execution
cannot find Node.js. It does not install or download tools, invoke analyzers, or
upload reports. Docker/Compose host versions, temporary workflow-validator
downloads, and pnpm dlx caches are outside this container inventory.

Help reports a separated final outcome on stderr. Shared `[RUN]` and `[INFO]`
labels are blue, `[OK]` is green, `[WARN]`/`[SKIP]` are yellow, and `[FAIL]` is
red for diagnostics and outcomes; plain and `NO_COLOR` output retains the same
labels. Help headings and introductory lines are indented two spaces, with
target entries indented four spaces beneath their group. The legacy `info`
target now displays `info_msg` rather than executing it. From the repository
root on the Docker host:

```bash
bash scripts/make/make.sh info info_msg="Local command information"
```

Help marks destructive and overwrite targets. Information commands retain their
native stdout content, with shared status messages on stderr. Wrapped Make
targets indent ordinary nonempty output lines by two spaces on both streams,
including redirected stdout; GitHub workflow commands remain at column zero.
From the repository root on the Docker host with development services running,
redirect the license summary without status banners:

```bash
mkdir -p build
make check-licenses > build/licenses.txt
```

License counts use the shared native color policy: terminal output highlights
counts, while redirected output is plain by default. `COLOR=always` forces
color; `COLOR=never` or a nonempty `NO_COLOR` disables it. The Composer license
query disables Xdebug for that process to avoid unnecessary debugger connections.

The read-only statistics commands below run from the repository root on the
Docker host. The first two need the running PHP development service; the license
summary also needs installed Composer dependencies. The builder command inspects
and may start the current host's Docker buildx builder, not the application
images.

```bash
make project-stats
make check-licenses
make docker-builder-platforms
```

`project-stats` counts tracked working-tree files and text lines by file type,
and by project area; it compares source and test sizes and counts excluded
lockfiles and recognized generated artifacts. CI publishes these three outputs
and selected `make tool-versions` entries as informational summaries on
non-scheduled runs. `make phploc` analyzes `src` and writes `build/phploc.json`;
its output and PHP Insights scores are summarized when PHP analyzers run.
PhpMetrics output is summarized when its test job runs. PR runs also summarize
changes by area from the merge base to the PR head.

To inspect a committed range, run from the repository root on the Docker host
with PHP development running, or inside that container:

```bash
make project-stats BASE_SHA="$(git rev-parse HEAD^)" HEAD_SHA="$(git rev-parse HEAD)"
```

Both inputs are required, nonempty full 40- or 64-character commit IDs available
in the container's Git checkout. Make arguments and environment variables are
supported; values are forwarded by environment name, not interpolated into
commands. Invalid or missing revisions fail. The read-only report compares the
merge base to the head, excludes uncommitted changes, and does not fetch commits.
Without either input, `make project-stats` retains its working-tree report.

[Direct in-container debugging](../scripts/README.md#project-stats-script).

Target groups, risk markers, execution routing, and wrapped labels share the
`REGISTER_TARGET` metadata in the matching target fragment. Recipe descriptions
remain beside their commands; help no longer guesses categories or risk from
target names. Registered commands are always `.PHONY`: a file named `help`,
`ecs`, or another command cannot suppress its execution. Report generators
remain commands even when their output files already exist.

Verify command output contracts from the repository root on the Docker host with
development services already running:

```bash
make test-command-output
make test-command-output COLOR=always NO_COLOR=1
```

To run a focused Make/output suite, use its target from the repository root on
the Docker host with the PHP development service running, or inside that
container:

```bash
make test-command-output-core
make test-make-launcher
make test-make-check-output
make test-make-quality-output
make test-make-lifecycle-output
make test-make-information-output
make test-pre-pr-checks
```

Each target runs only its named offline suite, preserves failure status, and
clears inherited native-color and grouped-output state for isolated fixtures.
The aggregate `make test-command-output` continues to run all ten suites.

Run the focused checker suites from the same directory and container setup:

```bash
make test-check-outcomes
make test-workflow-output
make test-composer-updates
make test-composite-action-shell
```

The composite-shell suite uses `shellcheck` from the PHP container's `PATH`.
Select another executable with `SHELLCHECK`, interpreted inside that container:

```bash
make test-composite-action-shell SHELLCHECK=/usr/bin/shellcheck
```

Missing executables and test failures fail Make. `make lint-workflows` continues
to select its pinned ShellCheck and run its existing suites; these focused
targets do not change either aggregate's coverage.

Run focused CI/Docker workflow regressions from the repository root on the
Docker host with the PHP development service running, or inside that container:

```bash
make test-ci-gates
make test-analyzer-workflow
make test-composer-cache
make test-ci-workflow-steps
make test-standalone-workflow-steps
make test-docker-image-workflow
make test-cve-remediation
```

Each target runs its existing offline suite, clears inherited native-color and
grouped-output state, and fails when the suite fails. External operations use
isolated fixtures; these commands do not run hosted jobs, build images, install
dependencies, or publish changes. `make lint-workflows` retains all seven suites.

Run the standalone Action/tool update regressions from the repository root on
the Docker host with development services running, or inside the PHP development
container:

```bash
make test-workflow-tool-updates
```

This target runs offline fixtures and fails when the suite fails. It remains
separate from `make test-command-output`. To run the suite directly inside the
PHP development container from the repository root:

```bash
python3 scripts/checks/tests/check-workflow-tool-updates-test.py
```

`make test-command-output` covers colors, stream preservation, failures,
cancellation, expected-negative cases, multi-target invocations, and host/CI
forwarding.

`COLOR=auto|always|never` controls shared statuses and native tool color flags;
nonempty `NO_COLOR` overrides color, including `COLOR=always`. In auto mode,
status color follows stderr's terminal and native color follows stdout's
terminal, excluding `TERM=dumb`. Host forwarding passes those choices
separately. GitHub analyzer formats stay plain regardless of status colors. ECS
and PhpMetrics use a streaming SGR-only filter in plain mode where native
disable flags are unavailable or unreliable. Configuration lint uses the shared
status helper directly. Tools without force-color support retain their native
detection. Blocking failures stay nonzero. Compose receives the resolved native
choice via `COMPOSE_ANSI`. `PROGRESS=auto|always|never` controls the spinner and
elapsed time shown for silent finite commands on an interactive terminal; it is
disabled in CI and with `NO_COLOR`. See [the progress indicator notes](../scripts/README.md#progress-indicator).
See [the regression guide](../scripts/README.md#output-contract-regressions) for
individual suites and the informational action-update exception.

Report generators identify their output paths after successful execution and
nonempty-file checks for declared local reports. These checks do not validate
schemas or establish freshness; Infection names its directory and leaves the
generated inventory to native output. `prepare-sonar-reports` creates
relative-path copies at `build/sonar/clover.xml` and `build/sonar/junit.xml`; it
requires existing nonempty test reports and does not upload anything.
`report-coveralls` runs the uploader separately: its verbose output
distinguishes JSON payload creation from the HTTP submission result. Local Psalm
JSON generation likewise does not imply Shepherd upload success. Psalm's final
status explicitly confirms analysis/local report completion, with Shepherd
upload success unverified: its plugin may skip submission or log upload errors
without changing the analysis exit status. Coveralls completion confirms the
client finished; consult its native HTTP status for submission confirmation.
Existing analyzer and uploader exit policies remain unchanged.

To inspect already generated test reports, run from the repository root on the
Docker host with the PHP development service running, or inside that container:

```bash
make validate-junit-report
make verify-test-reports
make test-report-summary
```

`validate-junit-report` validates `build/logs/junit.xml` before PhpMetrics.
`verify-test-reports` checks JUnit and Clover XML plus nonempty coverage and
PhpMetrics HTML indexes. `test-report-summary` prints PHPUnit totals and
available line coverage as Markdown. These targets read existing files only;
they do not run tests, generate reports or upload anything. Missing or unusable
inputs fail explicitly. Make statuses stay on stderr, preserving Markdown-only
summary stdout. See [the report helper guide](../scripts/README.md#ci-test-report-processing)
for report requirements and direct in-container debugging commands.

For direct commands, open a Bash shell inside the PHP container from the host:

```bash
make bash
```

Or open a Fish shell instead:

```bash
make fish
```

Both shells run inside the `php` service as the `dev` user. Compose maps this
user's UID and GID to your host user to avoid file-permission conflicts.

Both entry points enable filtered Make output after normal user configuration.
New development images also load this integration in ordinary Bash/Fish
sessions, including IDE terminals. Rebuild the development image to install the
startup changes; existing images/shells can use the explicit sourcing below
without a restart. Host personal startup files and production images are not
changed. The function applies only at the repository root, for every target; raw
`command make` intentionally bypasses it. For an existing Bash terminal on the
host or inside the PHP development container, enable filtering from the
repository root:

```bash
source scripts/make/make-shell.sh
```

For an existing Fish terminal in either context, use:

```fish
source scripts/make/make-shell.fish
```

Alternatively, invoke `bash scripts/make/make.sh <target>` without modifying the
current shell. These entry points suppress redundant GNU Make recipe-error
lines, not native diagnostics or useful Make setup errors, and retain failure
exit statuses. Raw `command make` can still print its own outer error line.

Before running any host-only command, leave the container shell:

```bash
exit
```

Host-only Make targets are `bash`, `fish`, `logs`, `start`, `start-build`,
`start-prod`, `daemon`, `daemon-build`, `daemon-prod`, `stop`, `ci-start`,
`ci-stop`, `pre-pr-checks`, `pre-pr-checks-all`, and all `docker-*` targets.

The `pre-pr-checks` target selects local checks from the committed
`BASE_SHA...HEAD_SHA` range (defaults: `HEAD^` and `HEAD`); uncommitted changes
are excluded. Empty or uncertain comparisons select all local checks. Use
`make pre-pr-checks-all` to always run every locally reproducible check,
regardless of the range. These targets combine host-side checks with project
checks forwarded to the PHP container. Run them from a host terminal with
development services running. Do not run host-only targets from an IDE Dev
Container terminal; use a separate host terminal.

Lifecycle commands report completion only after Compose succeeds. Development
`daemon` and `daemon-build` mean containers were started, not that the
application is ready. `daemon-prod` waits for Compose running/health checks but
does not verify HTTP. Foreground `start*` completion means the attached session
ended; interruption is reported as cancellation. Startup warnings describe
entrypoint dependency installation, key replacement, and migrations. Development
startup may install dependencies, replace JWT keys, and run migrations; local
production startup may replace JWT keys and run migrations. The CI startup
override bypasses application initialization.

Shells and streaming logs remain attached directly, with a `[RUN]` message and
no premature or final success banner. The shared command helper's
`COMMAND_OUTPUT_MODE=stream` mode executes these sessions in place, preserving
terminal descriptors and native exit/signal behavior. Its default run mode
handles finite commands, complete multi-step recipes, and information commands;
statuses stay on stderr. Wrapped Make targets indent ordinary recipe output on
both streams, while GitHub commands stay at column zero and the initial `[RUN]`
and final outcome stay level. Foreground `start*` retains session-ended and
cancellation reporting.

Invalid host/container contexts and rejected startup attempts return failure.
`stop` and `ci-stop` remove containers and networks while retaining named
volumes.

Shells and forwarded commands check only the PHP service, without requiring
optional development services. A running but unhealthy/starting PHP service
produces a warning and remains accessible for troubleshooting; a stopped or
absent service blocks execution. Logs can be followed for existing stopped
PHP/nginx/MariaDB containers. Startup checks only this Compose project's running
services, not globally matching container names. Help and dry runs do not query
Docker service state.

If startup reports that a service is already running, no services are changed.
To restart the project, run the following from the repository root on the Docker
host. This interrupts running services but retains named volumes. Replace
`make start` with your original startup command if using another mode:

```bash
make stop
make start
```

To leave services running and follow PHP, nginx, and MariaDB logs instead, run
from the repository root on the Docker host:

```bash
make logs
```

Press Ctrl-C to stop following logs without stopping the services.

Docker maintenance helpers affect all host resources, not just this project.
Warnings precede destructive operations; the existing prune confirmation is
unchanged. Empty kill/remove selections and declined confirmations report
`[SKIP]`. Build/QEMU helpers preserve their existing inputs and confirmations,
with success reported only after Docker completes.

CI uses the same development image via `make ci-start`, project Make commands,
and `make ci-stop`. The CI override bypasses application startup and keeps a
command container running. It shares `/app` with the checkout so reports remain
available to host-side artifact actions. The test job passes its database URL
into the container using `host.docker.internal` and the runner's assigned port.
Do not run `make configure-ci` locally: it is restricted to GitHub Actions and
replaces CI environment files and JWT keys.

The following block runs entirely on the **GitHub Actions runner host**, from
the checkout root, not in a container shell. The reusable bootstrap starts the
PHP container; subsequent project targets forward into it, while `make ci-stop`
runs on the host:

```bash
bash scripts/make/make.sh ci-start
bash scripts/make/make.sh install
bash scripts/make/make.sh tool-versions
bash scripts/make/make.sh composer-validate
bash scripts/make/make.sh check-skills
bash scripts/make/make.sh ci-stop
```

CI uses the launcher explicitly to filter both host and nested container Make
errors. In workflows, put `bash scripts/make/make.sh ci-stop` in an `always()` step
so failed checks do not skip cleanup. Keep CI setup separate from a running
local development stack; both use the same Compose PHP service.

The host Make targets pass your UID and GID to Compose. For IDE Dev Container
UID/GID configuration, see [UID/GID mapping](../.devcontainer/README.md#uidgid-mapping).

For a targeted test, run `phpunit <test-file-or-directory>` from the repository
root inside the PHP development container; no explicit runner path is needed.
For example:

```bash
phpunit tests/Unit/Rest/SearchTermTest.php
```

Use `make run-tests` for the full suite. See [the testing guide](TESTING.md) for
details.

### Makefile [ᐞ](#table-of-contents)

<a id="makefile"></a>

Symfony Flex comes with `Makefile` configuration so that you can easily run some
generic commands via `make` command. Below is a list of currently supported
(main commands) make commands, note that you can get this same list with just
running `make` command. This is a command inventory, not a runnable shell block.
Use the host-only classification above; other project targets run inside PHP,
either directly or through automatic host forwarding:

```text
bash                        # Get bash inside PHP container
application-info            # Display Symfony application information
cache-clear                 # Clear the application cache
cache-warmup                # Clear and warm up the application cache
check-dependencies-latest   # Check vendor dependencies for latest updates
check-dependencies-minor    # Check vendor dependencies for minor updates
check-dependencies-patch    # Check vendor dependencies for patch updates
check-licenses              # Check vendor licenses
check-security              # Check installed dependencies for known vulnerabilities
pre-pr-checks               # [OVERWRITE] Run checks selected for the PR commit
                            # range; may overwrite reports and image tags (host only)
pre-pr-checks-all           # [OVERWRITE] Run all local core PR checks; may
                            # overwrite reports; builds images overwriting local pre-PR tags
check-action-updates        # Check pinned GitHub Actions and available updates
show-action-pins            # Print current Action and workflow-tool pins as Markdown offline
show-workflow-tool-pins     # Print validated workflow-tool pins as TSV (TOOL_PINS_FILE=manifest)
check-workflow-tool-updates # Check workflow tools only; fail on updates or lookup errors
check-action-updates-strict # Check Actions and workflow tools; fail on updates or lookup errors
check-skills                # Validate skills and Markdown links inside Docker
check-requirements          # Check application runtime requirements
ci-start                    # Start development command container (CI host)
ci-stop                     # Stop and remove CI containers and networks;
                            # retain named volumes (CI host)
clear                       # Remove application and tool dependencies
clear-tools                 # Remove tool dependencies
composer-normalize          # Normalize composer.json
composer-require-checker    # Check declared Composer dependencies against code
composer-unused             # Find unused Composer packages
composer-validate           # Validate composer.json
configuration               # Display the current application configuration
configure-ci                # [OVERWRITE] Configure application and JWT keys
                            # (GitHub Actions only)
daemon                      # Start development in background; may install
                            # dependencies, replace JWT keys and run migrations
daemon-build                # Build and start development in background; may
                            # install dependencies, replace JWT keys and run migrations
daemon-prod                 # Build and start local production in background;
                            # may replace JWT keys and run migrations
docker-build-multi-platform # Build and push multi-platform image (asks
                            # PLATFORMS, DOCKERFILE, TARGET, TAG, BUILDER)
docker-build-platform       # Build image for single platform (asks
                            # PLATFORM, DOCKERFILE, TARGET, TAG)
docker-build-pre-pr-development # OVERWRITE: build and load the pre-PR
                                # development image
docker-build-pre-pr-production  # OVERWRITE: build and load the pre-PR
                                # production image, without production cache
docker-builder-platforms    # Show platforms supported by current buildx
                            # builder
docker-image-check-updates  # Report newer stable Docker Hub image versions
                            # (optional IMAGE; otherwise external Dockerfile images)
docker-image-check-updates-advisory # Report updates as warnings; errors still fail (IMAGE optional)
docker-check-php-minor      # Check next PHP minor with a temporary development image
docker-image-digest         # Show multi-platform index digest for image
                            # (asks IMAGE)
docker-image-verify-pins    # Verify external FROM and COPY image pins are
                            # multi-platform and match their tags
docker-image-update-pins    # OVERWRITE: apply same-major minor/patch updates
                            # and refresh existing Dockerfile digest pins
docker-kill-containers      # Kill running Docker containers across the host,
                            # including other projects
docker-prune                # Kill running containers across the host and prune
                            # unused Docker resources, including eligible volumes
                            # (data loss)
docker-remove-containers    # Remove Docker containers across the host,
                            # including other projects
docker-remove-images        # Remove Docker images across the host,
                            # including other projects
docker-setup-qemu           # Install QEMU emulators for cross-platform
                            # builds (asks PLATFORMS)
ecs-fix                     # Fix PHP coding style with ECS
ecs                         # Check PHP coding style with ECS
fish                        # Get fish inside PHP container
generate-jwt-keys           # Generate JWT authentication keys
generate-ssl-cert           # Generate self-signed SSL certificates in the PHP container
infection                   # [DESTRUCTIVE] Run Infection mutation tests;
                            # clear test cache and overwrite reports in build/infection
install-tools               # Install Composer tool dependencies
install                     # Install project Composer dependencies
lint-configuration          # Validate the configured application JSON
lint-markdown               # Lint Markdown files
lint-python                 # Lint Python files with Ruff
lint-workflows              # Validate GitHub workflows, shell, and action metadata
lint-compose                # Validate Compose variants and Dev Container JSON (CI PHP required)
ci-diagnostics              # Inspect bounded CI PHP state without logs or environment
check-composer-cache        # Check configured cache path and write access (COMPOSER_CACHE_DIR required)
lint-composite-action-shell # Check one action's shell (ACTION_FILE and SHELLCHECK required)
lint-yaml                   # Lint config YAML files
local-configuration         # [OVERWRITE] Overwrite .env.local and
                            # secrets/application.local.json from templates
logs                        # Follow PHP, nginx and MariaDB container logs
phpcs                       # Check PHP coding standards with PHP CodeSniffer
phpinsights                 # Analyze PHP code quality with PHP Insights
phplint                     # Lint PHP files with PHPLint
phploc                      # [OVERWRITE] Generate a PHPLOC JSON report
phpmetrics                  # [OVERWRITE] Generate a PhpMetrics HTML report;
                            # if build/logs/junit.xml is missing, run tests
                            # that clear build/logs and test cache
php-parallel-lint           # Lint PHP files with `php-parallel-lint`
phpstan-github              # [DESTRUCTIVE] Analyze PHP with PHPStan using GitHub
                            # output; clear application cache
phpstan                     # [DESTRUCTIVE] Analyze PHP code with PHPStan;
                            # clear application cache
prepare-sonar-reports       # Prepare relative report paths for host-side Sonar
project-stats               # Display project statistics
psalm                       # [DESTRUCTIVE] Analyze PHP code with Psalm;
                            # clear application cache and overwrite build/psalm.json
psalm-github                # [DESTRUCTIVE] Analyze PHP with Psalm using GitHub
                            # output and Shepherd; clear application cache and
                            # overwrite build/psalm.json
psalm-shepherd              # [DESTRUCTIVE] Analyze PHP with Psalm and submit to
                            # Shepherd; clear application cache and overwrite
                            # build/psalm.json
report-coveralls            # Upload coverage to Coveralls
validate-junit-report       # Validate existing JUnit input for PhpMetrics
verify-test-reports         # Verify existing XML and HTML test reports
test-report-summary         # Print existing PHPUnit totals and coverage as Markdown
run-tests-phpdbg            # [DESTRUCTIVE] Run PHPUnit tests with phpdbg;
                            # clear build/logs and test cache
run-tests-php               # [DESTRUCTIVE] Run PHPUnit tests with PHP;
                            # clear build/logs and test cache
run-tests                   # [DESTRUCTIVE] Run PHPUnit tests with phpdbg if
                            # available; clear build/logs and test cache
start                       # Start and attach to development; may install
                            # dependencies, replace JWT keys and run migrations
start-build                 # Build, start and attach to development; may install
                            # dependencies, replace JWT keys and run migrations
start-prod                  # Build, start and attach to local production;
                            # may replace JWT keys and run migrations
stop                        # Stop and remove application containers and
                            # networks; retain named volumes
test-make-routing           # Test local and CI Make command forwarding
test-docker-images          # Test Docker helpers offline with mocks (live pins:
                            # docker-image-verify-pins)
test-workflow-tool-updates   # Test Action and workflow-tool update discovery offline
test-command-output-core    # Test shared command output and streaming offline
test-make-launcher           # Test Make launcher and shell integration offline
test-make-check-output       # Test Make check command output offline
test-make-quality-output     # Test Make quality and maintenance command output offline
test-make-lifecycle-output   # Test Make lifecycle and Docker entrypoint output offline
test-make-information-output # Test Make help, information and report output offline
test-pre-pr-checks           # Test pre-PR check selection and routing offline
test-check-outcomes          # Test informational and blocking checker outcomes offline
test-workflow-output         # Test workflow validator output and caching offline
test-composer-updates        # Test Composer update automation offline
test-composite-action-shell  # Test composite action shell validation (SHELLCHECK=executable)
test-ci-gates               # Test CI gate decisions and summaries offline
test-analyzer-workflow      # Test analyzer job wiring, gates and reports offline
test-composer-cache         # Test Composer cache path and writability checks offline
test-ci-workflow-steps      # Test core CI workflow callers offline
test-standalone-workflow-steps # Test standalone workflow callers offline
test-docker-image-workflow  # Test Docker image maintenance workflow offline
test-cve-remediation        # Test CVE remediation boundaries offline
tool-versions               # Display installed runtimes and development tool versions
tool-versions-production    # Inspect running production Compose PHP runtime
tool-versions-stack-production # Inspect Docker and production Compose service versions
typecheck-python            # Check Python types with Pyright
update                      # Update Composer dependencies
update-tools                # Update Composer tool dependencies
sync-composer-php           # [OVERWRITE] Synchronize PHP patch manifests/locks;
                            # OLD_DOCKERFILE requires a readable container path
```

`check-skills`, `lint-workflows`, `check-requirements`, `test-make-routing`, and
`docker-image-verify-pins` show blue `[RUN]` status messages followed by green
`[OK]` on success or red `[FAIL]` with the command's exit code on failure.
Native diagnostics remain visible and failures still fail Make. The same
conventions apply to application tests, mutation tests, lint and static-analysis
targets, and Composer validation/checkers. Their summaries cover the entire
recipe, including preparation, and retain native progress, GitHub annotations,
and report paths. `run-tests` still selects PHP/phpdbg automatically and prints
only one final status. Setup, dependency mutation, cache, configuration,
key/certificate generation, cleanup, and PhpMetrics targets likewise report
success only after completion. Yellow warnings describe overwrites and deletions
before they happen, without adding new confirmation prompts. PhpMetrics requires
`build/logs/junit.xml`, automatically runs tests if it is missing (clearing
`build/logs` and the test cache), and stops if that prerequisite fails.
Update-check colors distinguish available updates (yellow) from failed checks
(red). Existing exit policies are preserved, including the informational
action-update Make wrapper. See the scripts guide for each target's outcome
policy and explicitly skipped optional security checks. See
[command status output](../scripts/README.md#command-status-output) for color controls,
regression checks, and offline versus live-check behavior.

For approved PHP patch platform synchronization, run from the repository root on
the Docker host with PHP development running, or inside that container:

```bash
make sync-composer-php OLD_DOCKERFILE=/app/old-Dockerfile
```

The explicit source must contain the old pin and be readable inside the PHP
container. The proposed pin comes from the current repository `Dockerfile`. This
`OVERWRITE` target updates root/tool Composer PHP constraints and platform
metadata without installing packages or allowing package version/reference
changes. It accepts only the same major/minor and verifies baselines when the tag
is unchanged. Errors remain nonzero, and partial changes may remain; review all
manifests and lockfiles afterward. No Git operations or image updates are
performed. Internal next-minor preparation is not exposed by this target.

[Direct diagnostics](../scripts/README.md#command-status-output).

To hide GNU Make's redundant recipe error-location lines without hiding command
diagnostics or changing the failure exit status, use the optional launcher from
the repository root on the Docker host with services running or inside the PHP
development container:

```bash
bash scripts/make/make.sh check-skills
```

Direct `make` continues to print its own recipe error lines unless the shell
integration is active. Shells opened with `make bash` load that integration
automatically, preserving the user's normal `~/.bashrc`.

For an opt-in Bash session integration, run from the repository root on the
Docker host with services running or inside the PHP development container:

```bash
source scripts/make/make-shell.sh
make check-skills
```

The function filters Make output only in this repository's root. Disable it with
`unset -f make`, or bypass it with `command make check-skills`.

Check pinned GitHub Actions and available updates from the repository root on
the host or inside the PHP container:

```bash
make check-action-updates
make check-action-updates-strict
make check-workflow-tool-updates
```

The existing target is informational for checker exits 1 and 2. The two new
check targets fail on updates, discovery/lookup errors, and all other nonzero
checker exits. Make translates recipe failures to its own nonzero status. These
read-only checks require GitHub network access; they never apply updates.

`make lint-workflows` runs actionlint (with ShellCheck), repository-wide `*.sh`
lint, action-validator and zizmor. It includes entrypoints, sourced helpers and
tests, not just CI scripts. Zizmor audits workflows for template injection,
credential persistence and excessive permissions using `.github/zizmor.yml`. Fix
findings where possible. For a deliberate exception, add an inline comment on
the reported line with the reason:

```yaml
run: echo "$VALUE" >> "$GITHUB_ENV" # zizmor: ignore[github-env] reason
```

Rule-wide changes belong in `.github/zizmor.yml`; see [`scripts/README.md`](../scripts/README.md)
for the full validator behavior.

Run focused validator diagnostics from the repository root on the Docker host
with the PHP development service running, or inside that container:

```bash
make show-workflow-tool-pins
make show-workflow-tool-pins TOOL_PINS_FILE=scripts/checks/workflow-validators.json
make lint-composite-action-shell ACTION_FILE=.github/actions/php-bootstrap/action.yml SHELLCHECK=/usr/bin/shellcheck
```

Inventory validates the entire manifest before emitting six tab-separated
columns: tool key, tag, repository, commit, AMD64 checksum and ARM64 checksum.
Stdout stays unchanged for redirection; statuses and errors go to stderr. The
default manifest is `scripts/checks/workflow-validators.json`; an explicit empty
or invalid path fails. No network lookup or download occurs.

The shell check requires one `ACTION_FILE` and a `SHELLCHECK` executable, both
interpreted inside the container. Quote paths containing spaces; executable
values cannot include flags. It never executes action bodies, skips
non-composite actions, and fails on findings, malformed metadata or tool-launch
errors. It does not replace metadata validation or the pinned ShellCheck used by
`make lint-workflows`. Make translates script failures to its own nonzero
status. For direct debugging inside the PHP container from the repository root:

```bash
python3 scripts/checks/workflow-validator-pins.py scripts/checks/workflow-validators.json
python3 scripts/checks/check-composite-action-shell.py --shellcheck /usr/bin/shellcheck .github/actions/php-bootstrap/action.yml
```

Print current Action and workflow-tool pins as Markdown from the repository root
on the Docker host with development services running, or inside the PHP container:

```bash
make show-action-pins
```

This inventory needs no upstream lookup and preserves Markdown stdout for
redirection; statuses go to stderr. For direct debugging, run inside the PHP
development container from the repository root:

```bash
bash scripts/checks/check-action-updates.sh --current-pins-md
```

Inspect CI state from the repository root on the Docker host:

```bash
make ci-diagnostics
```

This bounded check prints status, exit code, OOM and health only. No container
is an explicit successful result; failed Docker queries fail. It never prints
logs or environment, or starts services.

With the CI PHP service already running, validate all Compose variants and Dev
Container JSON, then check the mounted Composer cache:

```bash
make lint-compose
GITHUB_WORKFLOW=local-ci make check-composer-cache COMPOSER_CACHE_DIR=/home/dev/.cache/composer
```

`lint-compose` is host-only and uses the existing CI service for JSON parsing.
The cache target runs inside PHP; `GITHUB_WORKFLOW=local-ci` selects CI Compose
when called from the host. Its path is forwarded by name. It may create the
cache directory, but never installs dependencies or proves GitHub cache reuse.
Missing, mismatched or unwritable paths fail. These targets do not start
containers; do not start CI services alongside an incompatible local stack. For
direct host debugging:

```bash
bash scripts/ci/ci-failure-diagnostics.sh
bash scripts/ci/ci-validate-compose.sh
```

For direct cache debugging inside the CI PHP container from the repository root:

```bash
COMPOSER_CACHE_DIR=/home/dev/.cache/composer bash scripts/ci/check-composer-cache.sh
```

Run Docker maintenance checks from the repository root on the Docker host with
Docker, buildx, `jq` and `curl` available:

```bash
make docker-image-check-updates-advisory
make docker-image-check-updates-advisory IMAGE=php:8.5.13-fpm-trixie
make docker-check-php-minor
```

The advisory check reports updates without failing for availability alone;
lookup and pin-validation errors still fail.

The strict `make docker-image-check-updates` remains unchanged.

PHP readiness builds a candidate development image under a unique temporary tag
and checks existing lockfiles. The image is removed afterward, though build cache
may remain. No candidate or compatibility blockers are advisory; incomplete
checks fail.

Neither target rewrites tracked files, prepares upgrades, nor starts shared
services. A passing readiness report does not replace application tests or a
production build. Direct host invocations:

```bash
bash scripts/docker/docker-images.sh check-updates --advisory
bash scripts/docker/docker-images.sh check-php-minor
```

To rebuild and start development, use a **host terminal**. Stop the running stack
first (`make daemon-build` requires it):

```bash
make stop
make daemon-build
```

### Symfony Flex recipes [ᐞ](#table-of-contents)

<a id="symfony-flex-recipes"></a>

Run these Composer commands from the repository root inside the PHP development
container (`make bash` from the host):

```bash
composer recipes --help
composer recipes                         # List recipes and update availability
composer recipes --outdated              # List outdated recipes only
composer recipes vendor/package          # Inspect files, history, and update instructions
composer recipes:update --help
composer recipes:update vendor/package   # Apply one recipe update
```

Recipe updates change application scaffolding and `symfony.lock`, separately
from Composer package upgrades. The updater requires a clean tracked working
tree and index, applies patches, and automatically stages changes without
committing them. Inspect untracked files for collisions as well. Do not discard
or stash existing work merely to satisfy the clean-tree requirement.

Review `git status`, `git diff --cached`, and `git diff` after updating. A
successful command can still report conflicts or skipped files; resolve and
validate these before considering the update complete. Do not substitute a
forced `recipes:install` for an update without reviewing its overwrite risk.

Follow the [Symfony Flex recipe skill](../.github/skills/update-symfony-recipes/SKILL.md)
for the detailed workflow, preservation of project customizations, and
change-specific validation.

### Symfony console [ᐞ](#table-of-contents)

<a id="symfony-console"></a>

Run the examples in this section and all custom-command sections below **inside
the PHP development container**, from `/app`. Open a shell using `make bash` or
`make fish` from the host, or use an IDE Dev Container terminal.

List all Symfony console commands:

```bash
./bin/console
```

or

```bash
console
```

### Custom commands [ᐞ](#table-of-contents)

<a id="custom-commands"></a>

Project contains following custom console commands to help eg. user management:

```bash
./bin/console check-dependencies                    # To check dependency updates
./bin/console user:management                       # To manage your users and
                                                    # user groups
./bin/console api-key:management                    # To manage your API keys
./bin/console utils:create-date-dimension-entities  # Console command to create
                                                    # 'DateDimension' entities.
```

#### check-dependencies [ᐞ](#table-of-contents)

<a id="check-dependencies"></a>

Checks for dependency updates in the root project and tool dependency groups.
The progress bar shows the group currently being checked and a completion
message when all groups have finished.

Use `--level=latest`, `--level=minor`, or `--level=patch` to select the update
level. The default is `latest`.

Each dependency group has a 60-second timeout. Use `--timeout=120` to allow 120
seconds per group. The timeout must be a positive, finite number of seconds;
decimal values are supported.

From the repository root on the Docker host with the PHP development service
running, or from `/app` inside that container:

```bash
make check-dependencies-latest
make check-dependencies-minor
make check-dependencies-patch
make check-dependencies-patch DEPENDENCY_OPTIONS='--timeout=120'
```

Automation uses the same targets with `--format=json --locked` to inspect
lockfiles without installing tool dependencies. Add `--all` for transitive
packages. `--ignore-platform-reqs` is supported only for discovery of future
work, never for resolving updates. For example, on either execution surface:

```bash
make check-dependencies-minor DEPENDENCY_OPTIONS='--format=json --locked'
make check-dependencies-latest DEPENDENCY_OPTIONS='--format=json --locked --all --ignore-platform-reqs'
```

JSON stdout contains `{"projects":[{"path":".","packages":[]}]}`, with one entry
per root/tool project and package fields `name`, `version`, `description`,
`latest` and `warning`. Make status messages stay on stderr. JSON has no progress
or informational update warning; available updates still return success, while
missing locks, malformed Composer output and process failures remain nonzero.
The default `--format=table` retains installed-package checks and their progress
and warning output.

Make invokes `scripts/checks/check-dependencies.php`, which registers the same
Symfony command without booting the application kernel. It needs installed root
dependencies but not application configuration, a database or Runtime plugin
initialization. Direct equivalents inside the PHP development container, from
`/app`, are:

```bash
php scripts/checks/check-dependencies.php --level=minor --format=json --locked
bin/console check-dependencies --level=minor --format=json --locked
```

The `bin/console` entry point remains available when the application is
configured. To open a container shell from the Docker host:

```bash
cd /path/to/symfony-flex-backend
make bash
```

#### user:management [ᐞ](#table-of-contents)

<a id="usermanagement"></a>

This command is just a wrapper for following commands:

```bash
./bin/console user:create         # To create user
./bin/console user:create-group   # To create user group
./bin/console user:create-roles   # To initialize user group roles
./bin/console user:edit           # To edit user
./bin/console user:edit-group     # To edit user group
./bin/console user:remove         # To remove user
./bin/console user:remove-group   # To remove user group
./bin/console user:list           # To list current users
./bin/console user:list-groups    # To list current user groups
```

#### api-key:management [ᐞ](#table-of-contents)

<a id="api-keymanagement"></a>

This command is just a wrapper for following commands:

```bash
./bin/console api-key:create          # To create API key
./bin/console api-key:edit            # To edit API key
./bin/console api-key:change-token    # To change API key token
./bin/console api-key:remove          # To remove API key
./bin/console api-key:list            # To list API keys
```

#### utils:create-date-dimension-entities [ᐞ](#table-of-contents)

<a id="utilscreate-date-dimension-entities"></a>

Command to create `DateDimension` entities that can be used with date/time
related report queries.

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
