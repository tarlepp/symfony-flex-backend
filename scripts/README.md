# What is this?

<a id="what-is-this"></a>

This directory contains development and CI scripts grouped by responsibility.
Each group keeps its focused regression tests in a local `tests/` directory. The
top-level `tests/` directory is reserved for suites that span multiple groups.

Use existing Make targets as the user entrypoint. Run container-routed targets
from the repository root on the Docker host with PHP development running, or
inside that container. Host-only Docker targets stay on the Docker host;
`make help` identifies them with `[HOST]` and needs no running services. Direct
commands below are implementation diagnostics or explicit integration examples,
not replacements for the supported Make entrypoints.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Resources](#resources)
      * [Directory layout](#directory-layout)
      * [Command status output](#command-status-output)
        * [Progress indicator](#progress-indicator)
      * [Output contract regressions](#output-contract-regressions)
      * [Project stats script](#project-stats-script)
      * [Skill documentation checker](#skill-documentation-checker)
      * [GitHub Actions update checker](#github-actions-update-checker)
      * [GitHub workflow validator](#github-workflow-validator)
      * [CI change detection](#ci-change-detection)
      * [Local pre-PR check orchestration](#local-pre-pr-check-orchestration)
      * [CI result gates](#ci-result-gates)
      * [CI test report processing](#ci-test-report-processing)
      * [Docker multi-platform image helper](#docker-multi-platform-image-helper)

## Resources [ᐞ](#table-of-contents)

<a id="resources"></a>

### Directory layout

<a id="directory-layout"></a>

| Directory | Responsibility |
| --- | --- |
| `ci/` | CI setup, validation, reporting, and job gates |
| `checks/` | Repository checks, workflow validation, and their tests |
| `docker/` | Docker image and maintenance tooling, with Docker tests |
| `hooks/` | Read-only AI session preflight hooks and focused tests |
| `make/` | Make dispatch, shell integration, Compose, and pre-PR checks |
| `output/` | Shared output helpers and output-contract tests |
| `reports/` | Project/tool inventories and report preparation |
| `tests/` | Cross-group test runners |

When moving or renaming a script or helper, update references in callers and
tests, including paths derived from a script's location and fixture setup that
copies or invokes helpers. Keep those fixtures aligned with the production
directory relationships so they do not depend on files remaining siblings.

Use the [shared script conventions](../.github/skills/maintain-repository-scripts/SKILL.md#shared-script-conventions)
for formatting, headers, comments and caller lists in every script language. The
same skill covers placement and validation; language adapters add only
language-specific details.

* [Project stats script](reports/project-stats.sh)
  * This script is used to generate simple project stats. It will generate
    output with some basic stats about project.
* [Session start hook](hooks/session-start.sh)
  * `.github/hooks/session-start.json` registers this read-only `sessionStart`
    preflight. It reports sanitized branch, worktree, guidance, and PHP
    development-container availability. Its offline regression suite runs from
    `make lint-workflows`; static checks do not prove live-client support. If Bash
    is unavailable, the hook cannot start or emit an unavailable status.
* [Skill documentation checker](checks/check-skills.py)
  * Validates skill front matter, exact skills-index coverage, and relative
    Markdown links and anchors across repository Markdown files. Dependency and
    generated directories are excluded.
* [GitHub Actions update checker](checks/check-action-updates.sh)
  * Checks pinned GitHub Actions and workflow-tool release declarations, reports
    discovery issues (unpinned refs/conflicting versions), and checks for
    available version updates across major lines. Review compatibility and get
    approval before applying a major-version upgrade suggestion.
* [GitHub workflow validator](checks/lint-workflows.sh)
  * Validates all workflows and their supported shell steps, and separately
    validates local action metadata. Offline analyzer regressions exercise the
    actual prerequisite/final gate shell predicates, grouped steps and fail-safe
    category selection for PRs, pushes and merge groups using isolated Git
    repositories. The path matrix covers independent lint, analyzer, test, build
    and dependency/image-check selection, mixed changes, renames, unknown inputs
    and strict acceptance of expected skipped jobs.
* [Composer cache mount check](ci/check-composer-cache.sh)
  * Runs inside the CI PHP container to check Composer's effective cache path
    and write access. Offline regressions run through `make lint-workflows`.
* [Docker Hub authentication](ci/ci-docker-hub-auth.sh)
  * Runs on the GitHub runner for image update jobs, using optional credentials
    or anonymous registry requests. Offline regressions mock Docker.
* [Action update status](ci/ci-action-update-status.sh)
  * Runs on the GitHub runner and maps the containerized checker's exit status
    to the standalone workflow's advisory or failure result, writing an Action
    plan only after complete discovery.
* [Action update PR preparation](ci/action-update-pr.py)
  * Applies candidates to exact workflow, agentic frontmatter and local Action
    lines. The [publication guard](ci/action-update-pr.sh) uses the pinned compiler
    for agentic locks and checks the checkout, generated changes, changed paths
    and unchanged base before creating a reviewable PR.
* [Automatic PR rebasing](ci/auto-rebase.py)
  * Runs only from the trusted default-branch workflow and uses recorded branch
    tips or verified workflow-run metadata to rebase eligible PR stacks. Offline
    regressions use isolated Git repositories and run through `make lint-workflows`.

    See [operator guide](../doc/GITHUB_WORKFLOWS.md#automatic-pr-rebasing).
* [AI conflict workflow](ci/ai-conflict-proposals.py)
  * Selects one default-branch conflict, optionally by PR number on manual runs,
    and leaves stacked children untouched. Pins the live base tip, prepares
    immutable context, verifies resolutions and publishes guarded updates or PR
    decisions.

    The [mechanical policy](ci/conflict-resolution-policy.py) preserves compatible
    document sections and navigation without accepting AI-authored file contents.
    Both offline suites run through `make lint-workflows`.

    See [operator guide](../doc/GITHUB_WORKFLOWS.md#ai-conflict-resolution).
* [CI analyzer runner](ci/ci-run-analyzer.sh)
  * Runs the selected analyzer on the GitHub runner and captures PHP Insights
    output for its separate job summary.
* [Core CI workflow steps](ci/ci-workflow-steps.sh)
  * Replace executable YAML shell bodies with named Bash phases. Core phases
    cover tooling, lockfile audits, versions, PR statistics and metrics;
    reporting selects tokens and uploads Coveralls; overview phases reuse the
    shared renderer. Standalone phases cover bootstrap identity, PHP readiness,
    Composer synchronization and standalone overviews. YAML retains step
    conditions, environments, actions, permissions and artifacts. Run helpers
    from the repository root on the GitHub runner after checkout. They use the
    existing CI container for project commands; do not invoke maintenance or
    upload phases against a developer checkout for validation. Offline fixtures
    run through `make lint-workflows` on the Docker host or inside the PHP
    development container.
  * Related helpers: `ci-reporting.sh`, `ci-job-overview.sh` and
    `standalone-workflow-steps.sh`, all under `scripts/ci/`.
* [Draft pull request guard](ci/ci-block-draft.sh)
  * Fails required CI and dependency-review checks under their draft-PR
    conditions, after read-only checkout makes the script available.
* [Docker multi-platform image helper](docker/docker-images.sh)
  * Checks image version updates, resolves multi-platform image digests,
    verifies pinned base images and builds images for other platforms. Version
    update checks warn and skip newer candidates with no runnable platforms
    without failing the check; explicit digest resolution and pin verification
    remain strict.
* [Doctrine MariaDB synchronization](docker/sync-doctrine-mariadb.sh) and
  [CI MariaDB pin synchronization](docker/sync-ci-mariadb.sh)
  * Run as separate Docker image update workflow steps on the GitHub runner,
    correcting existing drift even when the image tag is unchanged. Offline
    regressions run through `make lint-workflows`.
* [PHP minor PR preparation](docker/prepare-php-minor-pr.sh) and
  [image update PR preparation](docker/prepare-image-update-pr.sh)
  * Prepare branch outputs, template-based PR bodies and saved update evidence
    on the GitHub runner. Offline regressions run through `make lint-workflows`.
* [Maintenance PR authentication](docker/select-maintenance-pr-auth.sh)
  * Requires App or PAT authentication on the GitHub runner; missing credentials
    skip PHP minor PRs and fail image, CVE, Composer, Action and rebase updates.
* [Package maintenance workflow phases](ci/package-maintenance.sh)
  * Owns extracted Composer/CVE workflow shell logic: existing-container
    execution, Make discovery, separate tool commits, package-only/base guards
    and summaries. Workflows retain named steps, environments, permissions,
    conditions, builds/scans, publication and cleanup. This is an internal
    workflow integration, not a user maintenance entrypoint. Workflow callers
    run from the checkout root on the GitHub runner with the existing CI PHP
    service, not inside it. The `{composer|cve}` mode selects policy; phases are
    `tools`, `commit-tools`, `application`, `prepare`, `verify` and `overview`.
    Composer also supports `install`, `discover` and `plan`. Discovery still uses
    the existing Make checks; this helper does not implement a second dependency
    checker. `commit-tools` creates runner-local commits and update phases
    modify files; do not run them against a developer checkout merely to validate
    wiring. Use the documented maintenance workflow dispatch for updates and the
    existing focused Make regression targets for local validation.
* [CVE source-run validation](docker/cve-source-run.sh) and [bounded remediation](docker/cve-remediation.py)
  * Validate same-repository CI evidence on the runner, audit application/tool
    lockfiles in the development container, and prepare patch-only Composer,
    targeted Debian and bounded pnpm updates. The [manual workflow guide](../doc/GITHUB_WORKFLOWS.md#manual-cve-remediation)
    covers UI inputs, supported fixes, credentials and pending PR CI.
* [Composer package updater](checks/update-composer-packages.py) and
  [major-upgrade issue reconciliation](ci/composer-major-issues.sh)
  * Run Composer `outdated` directly against root and tool lockfiles, resolve
    same-major updates inside the development container and reconcile one issue
    per base branch on the GitHub runner. The [Composer workflow
    guide](../doc/GITHUB_WORKFLOWS.md#composer-package-updates) covers UI
    dispatch, scheduling, credentials, update policy and pending CI.
* [Symfony recipe updater](ci/recipe-updates.py)
  * Uses [Flex recipe inspection](ci/inspect-recipe.php) in the PHP container and
    [checkout verification](ci/recipe-updates.sh) on the runner. CI makes runner-local
    commits; `make recipe-update` selects one recipe and `RECIPE=vendor/package`
    specifies one directly. Neither local mode commits. The [workflow guide](../doc/GITHUB_WORKFLOWS.md#symfony-recipe-updates)
    describes its fail-closed boundaries and manual dispatch. Local updates omit
    CI's publication path allowlist so valid recipe-managed paths can reach Flex
    and leave conflicts for review. Review root configuration, Docker, workflows,
    assets, and AI guidance changes as carefully as application changes. CI
    retains its stricter publication allowlist. File-safety checks still apply.
    Local preflight conflicts explicitly report that no changes were applied or
    staged and show manual inspection commands. Direct Composer updates bypass
    the guard and require review of protected paths.

    CI also proposes missing file-copy recipes in isolated attempts without
    overwriting existing files. Other installation configurators require manual
    review. Local Make usage remains update-only.
* [Kernel-free dependency command runner](checks/check-dependencies.php)
  * Registers the existing Symfony `check-dependencies` command for Make without
    requiring application configuration or Runtime plugin initialization. Root
    dependencies must be installed. See the [command reference](../doc/COMMANDS.md#check-dependencies)
    for default tables and lockfile/JSON mode.
* [PHP minor PR outcome](docker/php-minor-pr-outcome.sh)
  * Appends the migration PR outcome to the Actions job summary.
* [Image update overview](docker/image-update-overview.sh)
  * Appends maintenance outcomes and saved change evidence to the Actions job
    summary on the GitHub runner.
* [Docker digest comparison](docker/docker-image-digest-summary.py)
  * Compares digest-only updates using registry index metadata for maintenance
    pull requests. It is called by the Docker image update workflow on the host.
* [PHP readiness report](docker/php-minor-readiness-report.py)
  * Publishes shared PHP minor readiness evidence for the separate maintenance
    jobs and PRs, highlighting blockers in Actions and collapsing PR details.
* [PHP minor issue tracking](docker/php-minor-issues.py)
  * Uses readiness evidence and the GitHub CLI to track confirmed blockers and
    link matching issues from the migration PR.

### Command status output [ᐞ](#table-of-contents)

<a id="command-status-output"></a>

`scripts/output/command-output.sh` owns three command execution modes, all preserving
native stdout/stderr and the command's exit status:

| Mode | Use | Status |
| --- | --- | --- |
| `--run` (default) | Finite recipes and information | Start and completion |
| `--stream` | Shells and followed logs | Start only; execute in place |
| `--progress` | Self-reporting checks | None; the script prints its own |

Run mode streams output without buffering and reports success only after the
command exits successfully. Information commands use this same mode: status
messages stay on stderr. The Make dispatcher indents ordinary nonempty output
from both streams by two spaces, leaving GitHub workflow commands at column
zero. It removes whitespace-only padding adjacent to native `[OK]` lines and
trailing whitespace-only output so native success messages sit directly beside
the wrapper outcome. The opening `[RUN]` and final `[OK]` or `[FAIL]` stay level;
direct uses of the shared helper preserve child output unchanged. Direct Make
targets explicitly indent native child output where needed; pre-PR grouping adds
a target label and separators without changing child indentation. Self-reporting
targets own their output hierarchy in both contexts. Multi-step commands must
pass a fail-fast executable or the complete nested Make recipe, not a shell
function whose intermediate failures could be hidden by Bash conditional
execution.

Stream mode replaces the helper process using `exec`, retaining terminal
descriptors, signals, arguments, and native failures without completion
decoration. Pass `--stream` before the label when invoking the helper for this
mode. Make's `STREAM_COMMAND` uses this shared mode rather than a separate
inline shell implementation. Foreground `start*` remains in run mode because its
contract includes a final session-ended/cancellation status. Existing
`<label> <command> ...` invocations and sourced `output_run` callers remain
compatible.

`--status <status> <message>` prints a single shared status to stderr without
executing a command. It validates its arguments (usage errors exit 64), but a
valid notification always exits zero, even when displaying `[FAIL]`. Callers
must explicitly return failure when the underlying operation failed: Make's
host-context guard prints the message and then exits 1. Warnings use this
entrypoint rather than repeated `bash -c` source/printf snippets. Report-path
macros use `report-output.sh` to validate their files before printing a shared
`[INFO]` message.

`COMPOSE_RUN` shares the UID/GID environment and completion-message wrapper for
finite Docker lifecycle commands. Each target still owns its context guard,
mutation warning, Compose arguments, and precise completion text; shells/logs
continue using `STREAM_COMMAND`. Neither helper changes the command's exit
policy or introduces success before completion.

Shared output is used by `test-docker-images`, `check-skills`, `lint-workflows`,
`check-requirements`, `test-make-routing`, and `docker-image-verify-pins`, and
the quality targets below. Other targets retain their existing output until
migrated separately.

Quality targets include `run-tests*`, `infection`, `phpcs`, `ecs*`,
`phpinsights`, `phplint`, `php-parallel-lint`, `psalm*`, `phpstan*`,
`lint-configuration`, `lint-yaml`, `lint-markdown`, `lint-python`,
`typecheck-python`, `composer-normalize`, `composer-validate`,
`composer-require-checker`, and `composer-unused`.

Information and reporting targets also use the same wrapper: `configuration`,
`project-stats`, `application-info`, `tool-versions`, `check-licenses`,
`phploc`, `report-coveralls`, and `prepare-sonar-reports`. `tool-versions`
delegates its read-only development-container inventory to `tool-versions.sh`.
The development report includes installed runtimes, Composer tool packages,
Python packages, global pnpm packages, supporting utilities, and optional
validators on `PATH`. Host Make forwarding first adds Docker client/Engine,
Compose, nginx, and MariaDB versions from the selected host/services; stopped
services are noted without starting them. Direct container execution reports
only that container. Do not invoke the script directly on the Docker host; use
`make tool-versions` for development.

For PHP, loaded extensions, and direct runtime dependencies in an
already-running local production deployment, run from the repository root on the
Docker host:

```bash
make tool-versions-production
make tool-versions-stack-production
```

Both targets are host-only and always select `compose.yaml` plus
`compose.prod.yaml`, regardless of CI environment variables. The first checks
that PHP is running, then invokes the inventory script directly in `/app`,
without Make or development tools inside production. The second queries Docker,
Compose, nginx and MariaDB; stopped nginx or MariaDB services are noted without
starting them. Lookup and command failures remain nonzero. Shared color settings
apply to both reports.

The production image must contain the inventory script. Neither command starts
services; use the actual deployed PHP container, not the development container
with `APP_ENV=prod`. Compose selection alone does not prove that running services
use production images.

See the [command reference](../doc/COMMANDS.md#commands) for scope and execution.
Each complete recipe, including preparation, prints one `[RUN]` and a final
`[OK]` or `[FAIL]` without an intervening blank line. Ordinary recipe output is
indented two spaces on both streams, while GitHub workflow commands remain
unindented and boundary statuses share the same indentation level. `run-tests`
retains automatic PHP/phpdbg selection without duplicate summaries. A failed
preparation step cannot produce a success summary. The internal
`COMMAND_OUTPUT_RUN` Make variable prevents recursive decoration; callers should
not set it.

Native progress, diagnostics, GitHub annotations, analyzer options and report
paths remain unchanged apart from indentation of ordinary recipe output.

Quality summaries report the nested Make exit status (normally 2 on recipe
failure), while its native diagnostics retain the tool's exit code. Nested Make
recipe error lines are filtered before the final status, and the shell
integration filters outer Make error lines.

Markdown linting uses the readable status label `Markdown documentation`.

Markdown rule diagnostics gain a red `[FAIL]` prefix, retaining their original
file/line, rule, and message. The prefix respects the shared color controls and
remains readable without ANSI colors.

Make derives native color flags from the shared policy. Symfony/Composer use
`--ansi` or `--no-ansi`; CodeSniffer and parallel-lint use `--colors` or
`--no-colors`; PHPUnit uses `--colors=always|never`; plain Psalm uses
`--monochrome`. Infection passes the color choice to its test runner. Compose
receives the resolved native choice through `COMPOSE_ANSI`, without changing
lifecycle commands or service selection. The security check's Composer dry run
uses the shared native color choice.

PHPLoc colors console section headings and values when native color is enabled;
its JSON report is unchanged. It disables Xdebug for the PHPLoc process to avoid
debugger connection attempts. GitHub-format Psalm/PHPStan analysis stays plain,
independent of status colors, preserving annotations and JSON report formats.

The Symfony requirements checker follows the same native color policy. Forced
color uses its terminal support detection; plain mode filters ANSI decoration
without changing the checker's diagnostics or exit status. Xdebug is disabled
for the checker process to avoid debugger connection attempts.

The installed ECS renderer does not reliably honor `--no-ansi`, and PhpMetrics
hardcodes colors without a disable option. `scripts/output/native-output.sh` removes
only SGR decoration from their plain-mode output. PhpMetrics additionally
highlights metric headings and values in color mode and disables Xdebug for its
version and analysis processes. If JUnit is missing, its test fallback uses
Xdebug coverage mode without step debugging. Configuration lint uses the shared
blue `[INFO]` and red `[FAIL]` labels instead of embedded PHP colors. The filter
streams ordinary bytes, including partial lines, immediately; preserves separate
stdout/stderr and the child's TTY detection; and returns the command's status.
Filtering failures also fail the target. It never rewrites report files,
annotations, or other terminal controls. Enabled color executes the native
command unchanged. Tools with no force-color support (including ECS's TTY-only
renderer and parallel-lint installations lacking optional color libraries)
retain their native detection; `COLOR=always` does not manufacture decorations
or bypass tool-specific agent safeguards.

* `[RUN]` is blue and means execution started, not success.
* `[OK]` is green and appears only after successful execution/assertions.
* `[WARN]` and `[SKIP]` are yellow; `[FAIL]` is red for diagnostics and
  outcomes.
* `[INFO]` is blue context, such as a report path, not a success claim.
* Labels remain readable without color. Shared status messages use stderr,
  leaving child stdout and stderr unbuffered and otherwise unchanged.
* Status colors are owned by `command-output.sh`, not legacy Make printf
  constants. The action-update target calls `action-update-output.sh` directly;
  that script owns its intentional informational exit policy.
* `COLOR=auto` uses stderr's terminal for shared status messages and stdout's
  terminal for native tool color, excluding `TERM=dumb`. Host Make forwards both
  choices separately through `exec -T`. `COLOR=always` forces native ANSI color;
  `COLOR=never` disables it. A nonempty `NO_COLOR` overrides either choice.
  Native commands use supported flags or the narrow plain-output filter
  described above.
* The wrapper preserves command exit status, including failures and
  interruptions; Make itself may translate a failed recipe into exit 2. Existing
  informational update-check policies are unchanged.
* Top-level Make `[OK]` and `[FAIL]` outcomes follow details without a blank
  line. Nested results and direct helper calls keep their existing separation.
  Docker verification groups details by Dockerfile; action/tool checks group
  findings by repository and show aggregate counts. Warning outcomes never imply
  that updates were installed or that an upload succeeded.
* `make help` keeps its listing on stdout and reports its outcome on stderr.
  `make info info_msg="..."` displays a blue information message instead of
  executing the value as a shell command.

#### Progress indicator [ᐞ](#table-of-contents)

<a id="progress-indicator"></a>

Finite commands run through `output_run` (wrapped Make targets and script steps)
show a spinner with the label and elapsed time while the command is silent, and
add the duration to the final outcome, for example `[OK] phpstan (took 45.1s)`
or `[FAIL] phpstan (exit 1, took 12.0s)`.

* `PROGRESS=auto` (default) enables the indicator only when stderr is a
  terminal, `TERM` is not `dumb`, and `CI` and `NO_COLOR` are empty. Host Make
  forwarding resolves this before `exec -T` and passes it into the container.
  `PROGRESS=always` forces it; `PROGRESS=never` (or any other value) disables
  it, including the duration.
* `scripts/output/command-progress.py` relays output: terminal descriptors
  through a pseudo-terminal and other descriptors through pipes, so commands see
  the same descriptor kinds, colors, and progress bars as a direct run. Stdout
  stays separate from stderr when they differ, and exit codes and cancellation
  statuses are unchanged.
* The spinner is drawn on stderr only after a second of silence while the cursor
  is at the start of a line; it is cleared before any output, so prompts and
  native progress bars are never overwritten.
* Nested steps receive `PROGRESS=never`, so only the outermost run draws. Shell
  functions run directly with duration only, and commands run without the
  spinner when `python3` is unavailable.
* Self-reporting scripts that print their own `[RUN]` and outcome lines use
  `--progress <label> <command> ...`: it adds only the spinner and exports the
  start time, and the script ends with `output_outcome <status> <message>` to
  append the duration. `docker-image-check-updates`, `docker-image-digest`, and
  `check-action-updates` use this mode.
* `scripts/make/make.sh` forwards partial stderr lines, such as prompts and spinner
  frames, after a short pause instead of waiting for a newline; only text that
  can still become a Make recipe-error line is held back.
* When stdout and stderr are the same terminal, the outermost launcher (or host
  forwarding) exports `OUTPUT_PROGRESS_SHARED=1` and the relay sends the
  command's stdout through the stderr stream, so spinner clears and output stay
  ordered through `docker compose exec -T` and the stderr filter. Redirected
  stdout (`make target > file`) keeps its own stream unchanged.
* `make help`, `make info`, interactive shells, logs, and attached
  `docker compose up` sessions never show the indicator.

From the repository root on the Docker host with development services running:

```bash
make phpstan
make phpstan PROGRESS=never
```

With development services running, from the repository root on the Docker host:

```bash
make test-docker-images
make test-docker-images COLOR=always
make test-docker-images NO_COLOR=1
```

Native-tool examples use the same controls, from the repository root on the
Docker host with development services running:

```bash
make phpcs COLOR=always
make phpcs COLOR=never
make phpcs COLOR=always NO_COLOR=1
```

Development-image Bash and Fish startup automatically load the repository's Make
function, including ordinary Docker and IDE terminal sessions. The function
filters every target at the repository root and uses normal Make elsewhere. Bash
sources `docker/bash/make.sh`; Fish sources the integration from its development
configuration. Production shell setup is unchanged.

Existing container images need a rebuild to acquire these startup changes;
already-open shells need reopening to load updated image startup configuration.
No shared services are rebuilt or restarted automatically. From the repository
root on the Docker host, when it is safe to recreate your development services:

```bash
make stop
make daemon-build
```

For immediate use without recreating services, open a new container shell with
`make bash` or `make fish` from the Docker host.

Host startup files are never modified by this repository. Raw `command make` and
absolute GNU Make paths deliberately bypass the function and may still emit
recipe-error lines; suppressing those inside a Makefile would require hiding
failures.

The launcher removes only GNU Make's redundant recipe error-location lines
(including recursive Make lines). It preserves `[FAIL]`, native diagnostics,
stdout, and Make's original exit status. Missing targets, Makefile syntax
errors, and other Make diagnostics remain visible. Raw outer `make` invocations
still print their own recipe-error lines unless shell integration is active.

For filtered output without recreating services, open an integrated shell from
the repository root on the Docker host with the PHP development service running:

```bash
make bash
```

Then run the relevant command from the repository root inside the container:

```bash
make check-skills
make lint-workflows COLOR=always
```

The launcher does not add result messages to unmigrated targets or change their
failure policies. Color auto-detection happens before stderr filtering.

Shells opened through `make bash` or `make fish` automatically enable filtered
Make output after loading normal user configuration. Bash loads `~/.bashrc`;
Fish uses `--init-command` after its regular startup files. No image rebuild or
user configuration rewrite is needed. Existing shells and shells opened directly
through Docker or the IDE are unchanged.

Central host forwarding invokes the repository launcher, so container-side Make
recipe-error lines are filtered even when the host uses raw Make. Filtering the
host's outer line still requires the launcher or a shell function. CI Make
commands in `main.yml` and the shared PHP bootstrap use the launcher explicitly
on the runner host. This preserves native diagnostics, annotations, stdout, exit
policies, and existing job gates without installing a global replacement for
Make.

The Makefile's `REGISTER_TARGET` records are the single source for target help
groups, risk markers, execution routing, and wrapped-command labels. Each record
has `name,group,execution,risk,label` fields; the last two are optional, and the
label defaults to the target name. Descriptions stay beside the owning recipes
as `##` comments. Every registered command is declared `.PHONY` from
`COMMAND_TARGETS`, including help, direct scripts, wrapped recipes, and host
lifecycle commands. Same-named files never make these commands appear up to
date. Register commands rather than adding separate phony lists; actual
file-producing build rules should not be registered as commands. Host forwarding
still declares explicit forwarded goals phony to retain its existing dispatch
behavior.

`host` excludes a target from container forwarding; `wrapped` forwards from the
host and decorates the complete container-side recipe; `direct` forwards but
leaves decoration to the owning script. Make derives `HOST_TARGETS` and
`WRAPPED_TARGETS` from those records rather than separate inventories. The old
`QUALITY_TARGETS` name is replaced because wrapped recipes also cover setup,
information, and reports. `COMMAND_LABEL` and `COMMAND_OUTPUT_RUN` replace the
quality-specific internal names; callers should not override them.

The local pre-PR runner sets `OUTPUT_RUN_TARGET` for each nested Make command.
Make forwards it into PHP and appends `(make <target>)` to wrapped labels.
Direct targets that use `command-output.sh` automatically add the same suffix
and indent child output. Pre-PR targets use concise, human-readable labels
before the suffix, such as `Lint PHP files parallel (make php-parallel-lint)`;
self-reporting direct targets use descriptive top-level labels too.

Help reads the same records for categories and markers. Each group lists routine
commands first, then overwrite commands, then destructive commands, in
registration order within each risk level. Missing/invalid help metadata or
descriptions fail explicitly; Make rejects duplicate registrations and invalid
execution modes. Register every new public target and add its recipe description
instead of updating parallel routing lists or help regular expressions.

Application recipes rely exclusively on that central forwarding layer rather
than repeating host/container branches. Native commands, preparation, reports,
and informational exit policies remain in their owning recipes. Docker lifecycle
and interactive commands retain host-side guards and are not forwarded.
`scripts/make/compose-context.sh` checks Docker access and Compose service state
only when a target needs it; Make parsing and help do not query running containers.
Forwarded commands and Bash/Fish access require only a running PHP service, not
all optional development services. Running PHP with `starting` or `unhealthy`
health emits a yellow warning but remains accessible for troubleshooting.
Stopped, paused, restarting, or absent PHP blocks execution with `[FAIL]`.
Prerequisite failures identify the affected Make target. Stopped or absent PHP
also points to `make help GROUP=lifecycle` for startup choices. The checks do
not start services.

Logs require at least one existing PHP, nginx, or MariaDB container, including
stopped containers, so failed startup remains diagnosable. Startup guards query
this Compose project rather than matching global container names; running
services in unrelated projects do not block startup. Production uses its
override for the check; PHP shell access uses the same development/CI Compose
selection as execution. No waiting, health-policy change, or automatic restart
is introduced.

Rejected startup attempts name the running service and explain how to restart
with `make stop` followed by the original command, or keep services running and
follow application logs with `make logs`. Both options run on the Docker host;
Ctrl-C in the log follower leaves services running. See the [command reference](../doc/COMMANDS.md#commands)
for examples.

`make test-docker-images` runs offline regression tests of the helper itself,
using temporary Dockerfiles and mocked registry/Docker commands. It does **not**
validate the actual repository Dockerfile pins; its startup notice makes this
distinction explicit. To validate the real pins against the registry, run from
the repository root on the Docker host:

```bash
make docker-image-verify-pins
make docker-image-update-pins    # OVERWRITE: update existing Dockerfile pins
```

The test script owns its top-level `[RUN]` and final `[OK]`, without an extra
Make wrapper status. Indented blue `[RUN]` headings group manifest validation,
pinned tag/digest parity, version discovery/output formatting, registry
responses/pagination, Dockerfile discovery, lookup failures/retries, update-pin
validation, and aggregate results/empty discovery. Individual `[OK]` results are
indented beneath each heading, which receives a final `[OK]` when its scenarios
pass. Expected negative cases are passing tests when their rejection assertions
succeed. Case success is printed after its follow-up assertions, and failures
include the scenario, failed assertion where available, captured helper output,
and a final summary. Fixture-specific color controls do not change the test
runner's palette.

Run the output-contract and forwarding regression checks from the same host
directory with development services running:

```bash
make test-command-output-core
make test-make-check-output
make test-workflow-output
make test-make-launcher
make test-make-quality-output
make test-check-outcomes
make test-make-routing
```

The blocking check targets print `[RUN]` before their native diagnostics and
`[OK]` only after successful completion. Failures print `[FAIL]` with the
original command exit code and still fail Make; statuses 1 and 2 are not
silently accepted. The existing informational `check-action-updates` policy is
unchanged. Wrapper messages use stderr, preserving native stdout.

The Make recipe regression suite above uses offline command fixtures to exercise
success, failures, color controls, and command arguments. It does not perform
live registry validation or run the workflow validators themselves. To run the
real read-only checks, use these commands from the repository root on the Docker
host with development services running:

```bash
make check-skills
make lint-workflows
make check-requirements
make docker-image-verify-pins
```

`lint-workflows` downloads pinned validator releases, and
`docker-image-verify-pins` needs host Docker/buildx and registry access. The
routing target uses offline Docker mocks, not real service health checks.

Workflow validation shows named download/checksum and validation stages instead
of temporary checksum paths, grouped into four numbered sections separated by
blank lines: validator preparation, workflows, local actions, and tooling
scripts. Zizmor's per-file informational progress is quiet by default, while
warnings, findings, and ignored/suppressed counts remain visible. Set
`RUST_LOG=debug` inside the PHP container when troubleshooting zizmor logging.
The offline workflow-output suite covers these stages and failure propagation
without downloading or executing the actual validators.

The quality-output regression suite uses temporary fixtures to check every
migrated recipe, runner selection, report arguments, annotations, preparation
failures, and mixed goals without running real analyzers or application tests.
To exercise real quality recipes from the repository root on the Docker host
with development services running:

```bash
make lint-yaml
make composer-validate
make run-tests-php
```

The application-test recipe retains its existing test-cache cleanup and
regenerates `build/logs/clover.xml` and `build/logs/junit.xml`.

Setup and mutation targets also use completion-only status messages: `install`,
`ensure-config-schema`, `install-tools`, `update`, `update-tools`,
`cache-clear`, `cache-warmup`, `local-configuration`, `configure-ci`,
`generate-jwt-keys`, `generate-ssl-cert`, `clear`, `clear-tools`, and
`phpmetrics`. Yellow warnings describe what will change before cleanup,
overwrites, or dependency operations. `ecs-fix` and `composer-normalize` also
warn before rewriting files. These warnings do not introduce new confirmation
prompts; existing Composer hooks remain unchanged.

`make install`, the development entrypoint, and the Dev Container post-create
hook call `make ensure-config-schema` after installing dependencies. The target
leaves an existing schema file untouched. If the schema is missing, it rebuilds
the development cache, which can update the tracked `config/reference.php`, and
fails if Symfony does not produce the schema. This does not enable schema
validation or guarantee that an existing schema is current.

Configuration creation warns before replacing local/CI environment files; JWT
regeneration warns that existing tokens may become invalid. Warnings never
display configuration contents or key passphrases. Certificate generation keeps
valid files and stops immediately on an OpenSSL failure. The [certificate guide](../docker/nginx/ssl/README.md)
describes it and the host-only `trust-ssl-cert` target.

`clear-tools` deletes only `vendor` directories beneath `tools`, handles spaces
in paths, and does not traverse into vendor directories before deleting them.
Both dependency cleanup targets require dependencies to be reinstalled. When
`bin/console` is absent, `cache-clear` retains filesystem cleanup and
`cache-warmup` ends with `[SKIP]`, not a false success.

PhpMetrics checks `build/logs/junit.xml` and names that same file in its
prerequisite warning. If it is missing, the existing automatic application-test
run is retained, but failure stops report generation. A completed test run must
actually create `junit.xml` before PhpMetrics starts. Existing HTML report files
in `build/phpmetrics` may be overwritten.

Run setup/mutation regression checks from the repository root on the Docker host
with development services running:

```bash
make test-make-quality-output
make test-make-routing
```

These tests use isolated fixtures for installs, updates, configuration copying,
key/certificate generation, and failure handling. They do not update your
dependencies or replace your keys. Cleanup checks delete only temporary fixture
directories, not repository dependencies.

`make help` groups the documented target inventory by purpose. Run `[HOST]`
commands on the Docker host; other targets run directly inside the PHP container
or are forwarded there from the host. `[DESTRUCTIVE]` marks resource deletion or
shutdown (including cache cleanup); `[OVERWRITE]` marks configuration, key,
source-fixing, report-copying, and image-tag replacement commands. The list is
read from Makefile descriptions and shared target metadata, not a separate
help-only inventory. Help respects `COLOR` and `NO_COLOR` and remains usable
without Docker. Use `GROUP` to show only one purpose; omitted or `GROUP=all`
shows the full inventory. Unknown groups fail with the supported choices instead
of an empty successful listing. Each group heading shows its filter name.
Destructive commands remain in their groups in both full and filtered help.
Filtering changes only help output, not command routing. The heading and
introductory lines use the standard two-space Make output indentation, with
target entries indented four spaces beneath their group. Each section sizes its
target column independently. Descriptions align within each displayed section
and wrap at 100 columns when possible, with continuations aligned to the
description; long unbreakable words or target names may exceed that width. Shell
completion entries stay unwrapped.

Set `HELP_COMPACT=1` for the two-line layout and 80-column description wrapping;
long unbreakable words or target names may exceed that width. The default is
`HELP_COMPACT=0`. From the repository root on the Docker host or in the PHP
development container:

```bash
make help HELP_COMPACT=1
make help GROUP=quality HELP_COMPACT=1
```

From the repository root on the Docker host (no running services required):

```bash
make help
make help GROUP=quality
make help GROUP=docker COLOR=never
```

Available groups, in display order, are `lifecycle`, `setup`, `information`,
`tests`, `quality`, `checks`, `reports`, and `docker`.

Information commands retain their native stdout content: configuration JSON,
statistics tables, license counts, application/version information, and
digest/platform details. Wrapped Make output indents ordinary nonempty lines by
two spaces, including redirected stdout. GitHub workflow commands stay at column
zero. Status and report paths stay on stderr; redirects do not acquire success
banners.

License and statistics pipelines propagate failed commands instead of reporting
success based only on their final pipeline stage.

The existing configuration command still intentionally displays configuration;
added messages never repeat its values. License counts are extracted from
Composer JSON rather than its human-readable table, excluding headers and
version columns. Alternative licenses are joined with `OR`; empty license lists
are labeled `UNSPECIFIED`.

Successful report generators identify `build/logs/clover.xml`,
`build/logs/junit.xml`, `build/phpmetrics`, `build/phploc.json`, and
`build/psalm.json` as applicable. Infection identifies `build/infection`; its
native output owns the exact generated file inventory.
`scripts/output/report-output.sh` verifies every declared local report is a nonempty
file before printing its `[INFO]` path message. Test XML, Psalm/PHPLOC JSON,
PhpMetrics `index.html`, and prepared Sonar copies use this shared check.
Missing or empty outputs fail the target even if the generator returned zero.
This checks file availability, not schema validity or freshness of existing
reports. Infection names its report directory only; native output owns which
files its configured reporters actually generated.

Psalm's local JSON report message does not claim Shepherd upload success. The
installed Shepherd plugin can skip submission or print HTTP/cURL errors without
failing analysis. `psalm-shepherd` and `psalm-github` therefore finish with
analysis/local-report completion and explicit unverified upload status. Native
upload diagnostics remain visible and the existing exit policy is unchanged; a
successful analysis does not imply a successful submission. `report-coveralls`
retains verbose client output, including its configured JSON payload path and
HTTP submission status. A generated payload alone does not produce `[OK]` if the
client returns an upload failure. Its completion message confirms the client
finished and directs the reader to native HTTP status for upload confirmation,
rather than inferring success from JSON creation or dry-run completion. No
payload is dumped by the shared output helpers.

The PHPStan and Psalm Make targets use `flock` and the persistent
`var/.static-analyzers.lock` file to serialize cache clearing, analysis, and
report checks in the PHP development container. A concurrent analyzer waits
until the preceding target finishes. Do not remove the lock file during an
analyzer run. Direct commands, other cache-clearing targets, and separate
containers sharing `build/psalm.json` do not participate in this lock.

`prepare-sonar-reports` checks both nonempty source reports first, prepares
relative-path copies in temporary files, then replaces the local copies. It
names `build/sonar/clover.xml` and `build/sonar/junit.xml` and explicitly states
that no upload occurred. It does not alter the source reports. The host-side
Sonar action performs upload separately.

Run the information/reporting regression checks from the repository root on the
Docker host with the PHP development service already running:

```bash
make test-make-information-output
make test-make-quality-output
```

These checks use temporary report fixtures and mocked generators/uploaders; they
never contact Coveralls or Sonar. Read-only help needs no running services:

```bash
make help COLOR=never
```

Docker lifecycle commands use blue `[RUN]` messages and report completion only
after Compose exits successfully. Development `daemon*` startup does not wait
for readiness. `daemon-prod` retains `--wait` and reports only Compose's
running/health checks, not HTTP verification. `ci-start` still starts only PHP
with initialization disabled; it does not prove application readiness.
Foreground `start*` completion means the attached session ended, not that the
application is healthy. Exit 130/143 is a yellow cancellation with a nonzero
status, not green success or a red execution failure.

`bash`, `fish`, and `logs` print `[RUN]` before directly executing Compose,
without wrapping or redirecting their interactive session or streaming output,
and without a final success banner. Host-only targets fail explicitly when
called inside a container. Startup rejects already-running services in this
Compose project, while unavailable PHP shell contexts fail explicitly. Logs
remain accessible when the selected services have stopped.

Docker builds and QEMU registration warn before mutation and report completion
only after Docker succeeds. Existing confirmations remain mandatory for QEMU and
registry pushes; declining prints yellow `[SKIP]` and retains exit 0. Build
success does not prove runtime behavior.

Host-wide cleanup helpers warn that they affect unrelated projects too. Prune
retains its existing `y` confirmation; declining or reaching end-of-input skips
without changes. Empty resource lists skip kill/remove operations rather than
invoking Docker without IDs. Listing and mutation errors remain visible and stop
further operations; prune never follows a failed container kill. No maintenance
command is restricted to this Compose project.

Run offline lifecycle regression tests from the repository root on the Docker
host, with the PHP development service already running:

```bash
make test-make-lifecycle-output
make test-make-routing
make test-docker-images
```

The lifecycle fixtures mock Docker, including confirmations and failures. They
do not build images, start/stop services, register emulators, publish registry
tags, or prune real Docker resources.

Update and security checks distinguish findings from execution failures:

* `check-action-updates` shows yellow updates and red discovery/lookup failures.
  Its direct checker returns 0 for current pins, 1 for updates, and 2 for failed
  discovery or lookups. The informational Make target still accepts 1 and 2,
  explicitly reporting that policy rather than claiming a clean result.
* `check-dependencies-*` keeps its existing informational success status for
  available updates, with yellow new-version values and a warning summary. A
  failed Composer invocation still fails the command and Make. Optional
  `DEPENDENCY_OPTIONS='--format=json --locked'` produces machine-readable
  root/tool reports; statuses remain on stderr and missing locks fail.
* `docker-image-check-updates` keeps exit 1 for updates **or** failed checks.
  Its yellow summary means updates only; its red summary separately counts
  failed checks and updates. Skipped versions remain yellow and return success.
  CI uses the direct script's `check-updates --advisory` mode: confirmed updates
  return success with visible warnings, while failed checks remain nonzero.
  `docker-image-verify-pins` remains blocking for invalid, unresolvable, or
  tag-mismatched pins.
* `check-security` remains blocking for advisory-constraint, cache-refresh, or
  installed-package audit failures. If the optional local checker is absent, a
  yellow `[SKIP]` replaces its previous silent omission; exit success is
  preserved, but it does not claim that all security checks ran.

### Output contract regressions [ᐞ](#table-of-contents)

<a id="output-contract-regressions"></a>

Run the consolidated offline suite from the repository root on the Docker host,
with the PHP development service already running:

```bash
make test-command-output
make test-command-output COLOR=always
make test-command-output COLOR=never
make test-command-output COLOR=always NO_COLOR=1
```

Host invocations forward into the PHP development container, including when
`GITHUB_WORKFLOW` selects the CI Compose override. Inside that container, the
same `make test-command-output` command runs directly. Container availability is
required; this target never falls back to host Python or other project tools.

To investigate a failing suite without rerunning the aggregate, run its Make
command below from the repository root on the Docker host with the PHP
development service running, or from the repository root inside that container.
Each command runs only its named suite and returns nonzero on failure.

The table covers all ten suites in the aggregate. Suite filenames identify the
implementation, not commands to run directly. Files are in `scripts/make/tests/`,
except the core suite in `scripts/output/tests/` and the checker-outcome and
workflow-output suites in `scripts/checks/tests/`.

| Command | Suite |
| --- | --- |
| `make test-command-output-core` | `command-output-test.py` |
| `make test-make-launcher` | `make-launcher-test.py` |
| `make test-make-check-output` | `make-check-output-test.py` |
| `make test-make-quality-output` | `make-quality-output-test.py` |
| `make test-make-lifecycle-output` | `make-lifecycle-output-test.py` |
| `make test-make-information-output` | `make-information-output-test.py` |
| `make test-check-outcomes` | `check-outcomes-test.py` |
| `make test-workflow-output` | `lint-workflows-output-test.py` |
| `make test-make-routing` | `make-container-test.sh` |
| `make test-pre-pr-checks` | `pre-pr-checks-test.sh` |

For example, investigate quality-command output with:

```bash
make test-make-quality-output
```

Focused targets clear inherited native-color and grouped-output state so fixture
commands can select their own output policy.

The aggregate `make test-command-output` executes ten suites: shared statuses and
expected-negative Docker scenarios, Make filtering/shell integration, blocking
checks, quality/mutation recipes, lifecycle commands, information/reports, check
outcome policies, workflow output, host/CI forwarding, and pre-PR check selection.
It stops on the first failed suite and prints the aggregate `[OK]` only after all
suites succeed.

Output follows `make lint-workflows`: suite statuses and unittest diagnostics
are indented two spaces, and each suite's output stays between its `[RUN]` and
outcome. The redundant unittest `OK` footer is omitted; failures, counts,
timings and skips remain visible. Forwarding diagnostics use the same two-space
indentation while preserving stdout/stderr and exit status.

The Docker scenario suite is exercised by the shared-status tests. All Docker,
registry, configuration, dependency, key, and upload mutations use isolated
fixtures or mocks. This does not prove live service health, registry
availability, successful uploads, or real application-test report generation.

Coverage includes forced/plain/auto color, `NO_COLOR`, stdout/stderr
preservation, progress indicator policy and terminal relaying, missing
executables, blocking failures, explicit skips, interruptions, expected-negative
assertions, CI environment forwarding, dry runs, and multiple Make goals.
Missing tools and blocking checks remain nonzero. An expected-negative scenario
reports `[OK]` only after verifying the intended failure and diagnostics.
Successful earlier stages may remain visible before a later failure; no failed
stage or aggregate reports success.

The launcher suite also exercises the combined boundary: the real Makefile and
launcher forward through a Docker mock into nested container recipes. Its matrix
covers local/CI Compose selection, colored/plain/`NO_COLOR` output, same-named
command files, missing generated reports, filtered report help, and multiple
goals with and without `--keep-going`. It verifies structured native stdout,
both levels of Make-error filtering, report failure propagation, and isolation
of upload-client completion messages. Independent later targets may succeed
under `--keep-going`, but the overall invocation remains nonzero. It
additionally checks default development shell hooks and injects an exit-64
recipe for every registered command name, individually and with `--keep-going`.
Native `[FAIL]` diagnostics remain visible while GNU Make recipe-location errors
are removed and the invocation remains nonzero. These injected failures cover
the filter contract, not live execution of every target.

To run only this integration suite from the repository root on the Docker host,
with the PHP development service running:

```bash
make test-make-launcher
```

Without `--keep-going`, Make stops before later goals after a blocking failure.
With `--keep-going`, an independent later target may succeed and print its own
`[OK]`; the invocation still exits nonzero. The informational action-update
wrapper is the established exception: direct checker exits 1/2 produce
`[WARN]`/`[FAIL]` while its Make target deliberately returns success.

Color controls apply to shared statuses, not every native tool's formatting.
`COLOR=auto` enables color only on a suitable stderr terminal; host forwarding
resolves this before `exec -T`. `COLOR=always` forces color, `COLOR=never`
disables it, and any nonempty `NO_COLOR` takes precedence. `TERM=dumb` disables
automatic color. Labels remain meaningful without ANSI escapes.

If a suite fails, retain its native diagnostics and run its focused Make target.
For example, from the repository root on the Docker host with the development
service running:

```bash
make test-make-quality-output
```

For approved PHP patch synchronization, the user entrypoint is
`make sync-composer-php`, backed by `scripts/sync-composer-php.sh`. From the
repository root on the Docker host with PHP development running, or inside that
container:

```bash
make sync-composer-php OLD_DOCKERFILE=/app/old-Dockerfile
```

Provide an old Dockerfile saved at a path readable inside the container; the
current repository `Dockerfile` is the proposed pin. No default source or Git
revision is inferred. The `OVERWRITE` target may update PHP requirements and
platform values in root/tool manifests and refresh lock metadata without
installing packages. Plugins and scripts are disabled. Package versions and
source/dist references must remain unchanged; partial changes may remain after a
failure. Review the full diff before committing. The helper accepts only
same-major/minor patch synchronization through this target and verifies baseline
drift when the tag is unchanged. It does not update the Dockerfile, stage files,
or expose internal next-minor preparation.

This target can modify manifests and lockfiles; use isolated fixtures for
validation rather than running synchronization against unrelated local work.

### Project stats script [ᐞ](#table-of-contents)

<a id="project-stats-script"></a>

File: `scripts/reports/project-stats.sh`

From the repository root on the Docker host with the PHP development service
running, or inside that container:

```bash
make project-stats
make project-stats BASE_SHA="$(git rev-parse HEAD^)" HEAD_SHA="$(git rev-parse HEAD)"
```

With no revision inputs, the target retains its working-tree report. To inspect
committed changes, supply both full 40- or 64-character commit IDs via Make
arguments or environment variables. Empty, unpaired, malformed or unavailable
revisions fail explicitly; branch names and abbreviated IDs are not accepted.
The comparison uses the merge base, not a direct base-to-head diff, and ignores
uncommitted changes. It is read-only and does not fetch missing commits.

The table covers Git-tracked working-tree files across the repository, including
extensionless files and dotfiles, except recognized generated artifacts.
Exclusions are `*.lock`, `package-lock.json`, `npm-shrinkwrap.json`,
`pnpm-lock.yaml`, `bun.lockb`, minified JavaScript and CSS (`*.min.js` and
`*.min.css`), their source maps (`*.js.map` and `*.css.map`), and
`config/reference.php`. Other generated files are included unless covered by these
rules; reviewed Doctrine migrations remain included. Extensions are grouped
case-insensitively; dotfiles without another suffix are listed by name. The
summary reports included files, grouped file types, text lines, and the top
three types by files and text lines. Ties are ordered by type; types with zero
text lines are omitted from that ranking. Counts reflect current working-tree
contents rather than staged contents. A missing included tracked file fails the
command.

The area table separates `src/`, `tests/`, `config/`, `doc/`, tooling
(`scripts/`, `.github/`, `tools/`, `docker/`, `.devcontainer/`) and other
tracked files. A separate comparison shows source and test counts without
claiming to measure coverage or quality. Exclusion counts distinguish lockfiles
from recognized generated artifacts.

On pull requests, CI additionally compares the merge base with the PR head,
grouping added, deleted and modified files and added/deleted Git diff lines by
the same areas and exclusions. Renames count as deletions and additions; binary
files are counted separately without line totals. The comparison requires both
full commit IDs and is omitted for non-PR events. If it cannot be computed, the
informational summary step fails visibly without blocking CI.

Symlinks and files containing NUL bytes count as files but contribute no text
lines; binary detection is based on NUL bytes and may not recognize every binary
format. Text lines count newline characters, as with `wc -l`. Headings and
totals follow the shared native `COLOR` and `NO_COLOR` policy; redirected output
is plain by default.

### Skill documentation checker [ᐞ](#table-of-contents)

<a id="skill-documentation-checker"></a>

File: `scripts/checks/check-skills.py`

From the repository root on the Docker host with the PHP development service
running, or inside that container, use the Make target:

```bash
make check-skills
```

Python automatically uses `/home/dev/.venv` in the container. See [Python tooling](../.devcontainer/README.md#python-tooling)
for details.

This Python check uses the installed PyYAML package and also runs via
`make check-skills` in the documentation CI job, using the existing Compose
`php` development service rather than running Python directly on the runner. It
validates local file links and Markdown anchors across repository Markdown files,
skill metadata and index coverage, agent declarations and local agent references,
and repository hook configuration.

Hook checks cover the [repository contract](../doc/AI_RULES.md#repository-hook-contract)
and require each command to be a direct executable repository script path
without arguments. They do not execute scripts, inspect script behavior, verify
tool availability or permissions, or prove that any client loads the hooks.

### GitHub Actions update checker [ᐞ](#table-of-contents)

<a id="github-actions-update-checker"></a>

File: `scripts/checks/check-action-updates.sh`

From the repository root on the Docker host with the PHP development service
running, or inside that container, choose the relevant command:

```bash
make check-action-updates
make check-action-updates-strict
make check-workflow-tool-updates
make show-action-pins
```

The existing `check-action-updates` target treats checker exits 1 and 2 as
informational. The strict target checks Actions and tools; the tool-only target
checks only workflow tools. Both fail on every nonzero checker exit. Make
translates recipe failures to its own nonzero status.

`show-action-pins` preserves Markdown stdout without upstream lookups, with
statuses on stderr. Read checker diagnostics to distinguish updates from
discovery or lookup failures; Make does not preserve the exact checker code.

Agentic Markdown frontmatter is included in routine Action updates. The workflow
regenerates paired locks with the pinned compiler and rejects unrelated generated
changes. Compiler-owned pins are reported separately and never added to the
update plan. Shared or expanded old pins block publication of the batch because
the guard cannot identify which generated references are authored.

Underlying checker exit codes (not Make exit codes):

* `0` = no discovery issues and no updates found
* `1` = updates available
* `2` = discovery issues found (for example unpinned refs or conflicting
  versions)

Action checks compare both the version label and pin with the latest candidate
tag's commit, preferring peeled commits for annotated tags. Candidates are stable
`X.Y` or `X.Y.Z` tags with an optional `v` prefix; prerelease, build-metadata and
other suffix tags are excluded. Same-version pin differences (including moved
tags or tag-object pins) return `1` and show the old SHA, candidate commit, and
source locations. Numeric ordering ignores the optional `v` prefix while
retaining the exact tag for commit lookup; equivalent versions prefer the
`v`-prefixed tag. When an Action's current version is major-only and no stable
dotted version tags exist, it compares its major-only tags instead; full-version
pins do not use that fallback. Missing or malformed candidate SHAs and failed
lookups return `2`. The informational Make wrapper preserves success for handled
checker exits `1` and `2`; read its findings and summary. Lookup failures identify
the repository and distinguish timeouts (10 seconds for Actions, 20 seconds for
tools) from Git errors, retaining Git's stderr diagnostics. Successful lookups
without usable stable tags or a valid candidate SHA report those data problems
separately rather than suggesting network failure.

The Make wrapper indents checker details two spaces beneath the top-level status
and outcome. Direct checker invocations, including scheduled CI, retain their
existing output.

For maintenance, `discover_actions_in_file` owns parsing for both workflows and
composite actions. Discovery includes top-level `.yml`/`.yaml` workflows and
recursive `action.yml`/`action.yaml` metadata under `.github/actions/`, matching
the workflow validator's file coverage. Missing directories, inventory failures,
and unreadable files return discovery errors while other sources continue; empty
directories are allowed. `--tools-only` skips action discovery.

Action checks store named outcomes, candidate versions, and commits by
action/version key; rendering reads those results and the original source
locations without packing fields into delimited strings. `main` coordinates
discovery, repository checks, summary, and final exit status.

Run the offline Action/tool regressions from the repository root on the Docker
host with the PHP development service running, or inside that container:

```bash
make test-workflow-tool-updates
```

The target uses the existing container routing, preserves test failures, and is
separate from `make test-command-output`.

### GitHub workflow validator [ᐞ](#table-of-contents)

<a id="github-workflow-validator"></a>

File: `scripts/checks/lint-workflows.sh`

`scripts/ci/ci-failure-diagnostics.sh` runs on the Docker host before cleanup when
a PHP-bootstrap job fails, including standalone Action and Docker image update
jobs. It prints only PHP container status, exit code, OOM flag and health enum,
never raw logs, environment or full inspect data. It queries only the CI Compose
project's PHP service, accepts at most five container IDs and gives each Docker
command ten seconds. Unexpected output or Docker failures produce explicit
nonzero errors without echoing raw data. It does not start, stop or modify
containers. CI still cleans up if diagnostics fail; cancelled runs retain cleanup
without starting failure diagnostics.

From the repository root on the Docker host, inspect existing CI container state
without modifying it:

```bash
make ci-diagnostics
```

The configuration job's separate `scripts/ci/ci-validate-compose.sh` runs on the
Docker host. It checks development, production, CI and Dev Container Compose
variants with `config --quiet`, then invokes Python's strict JSON parser in the
existing CI PHP service for `.devcontainer/devcontainer.json`. It resolves the
repository root from its own location, stops on the first failure and preserves
that command's status. It never starts containers or runs application setup.
This validates configuration syntax, not Dev Container schema or IDE behavior.
Changes select Compose and workflow checks; ShellCheck and mocked execution
regressions run through `make lint-workflows`.

From the repository root on the Docker host with the CI PHP service already
running:

```bash
make lint-compose
```

Neither host target starts containers. `lint-compose` requires the existing CI
PHP service for JSON parsing; `ci-diagnostics` succeeds with an explicit message
when no PHP container exists.

Check Composer's cache configuration and write access from the repository root
on the Docker host with the CI PHP service running:

```bash
GITHUB_WORKFLOW=local-ci make check-composer-cache COMPOSER_CACHE_DIR=/home/dev/.cache/composer
```

The override selects CI Compose, not container detection. The cache path is
forwarded by environment name and interpreted inside the container. Missing or
mismatched paths and unwritable directories fail; a missing directory is
created. No dependencies are installed and GitHub cache restoration is not
verified. To run the same check from the repository root inside the running CI
PHP container:

```bash
make check-composer-cache COMPOSER_CACHE_DIR=/home/dev/.cache/composer
```

The validator first runs `scripts/ci/tests/ci-gates-test.py` offline. It checks
that both aggregate CI gates stop on workflow cancellation, container cleanup
remains unconditional, and the actual Bash result checks still reject failed,
cancelled and unexpected skipped prerequisites. These regressions do not execute
GitHub jobs or simulate its scheduler.

Output uses five numbered stages: CI gate contracts, validator preparation,
workflow validation, local action validation and tooling script validation. Each
completed stage has an `[OK]` outcome at the same level as its `[RUN]`. Every
regression suite has a named start and outcome, and native test output, warnings
and errors remain visible. Each check keeps its `[RUN]`, native output and
outcome together; one blank line separates it from the next check. The first
nested `[RUN]` follows its parent heading without a blank line. Inner status
lines are indented two spaces beneath their numbered stage. The test runner
indents unittest diagnostics two spaces by default. It omits separator lines,
its standalone `OK` footer, and trailing blank lines, leaving `[OK]` as the
success indicator. Nested callers can increase the diagnostic indentation.
Counts, timings, skips, and failure details remain visible; direct suite
invocations retain unittest's usual output. Composite-shell diagnostics are
indented one level below their `[RUN]`. Other validator diagnostics use
`scripts/output/native-output.py --indent` to stream both output channels with
two-space indentation, preserving colors and exit status. The download/cache
helper uses the same relay; its path is
`scripts/checks/download-workflow-validator.sh`. Curl and checksum errors align
with other native diagnostics without changing download limits, cache
verification or failure statuses.

The validator uses non-exported `OUTPUT_RUN_GROUPED=1` and
`OUTPUT_STATUS_INDENT='  '`; other commands retain their existing spacing. The
aggregate success status follows the final suite outcome with no blank line.

ShellCheck's script pass is labeled `Repository shell scripts (ShellCheck)`.

The offline CVE suite, `scripts/docker/tests/cve-remediation-test.py`, also runs
here. It covers discovery, patch-only updates, package-only publication,
unsupported findings, source-run trust and final-validation reporting.

The local certificate suite, `scripts/docker/tests/local-certificates-test.py`,
also runs here. It covers creation, renewal, address limits, Nginx startup order
and browser trust commands, with real OpenSSL and mocked system commands.

Run individual CI/Docker suites from the repository root on the Docker host with
the PHP development service running, or inside that container. Select the
command matching the area you are investigating; running every command is not
required for a focused check:

```bash
make test-ci-gates
make test-analyzer-workflow
make test-composer-cache
make test-ci-workflow-steps
make test-standalone-workflow-steps
make test-docker-image-workflow
make test-cve-remediation
make test-local-certificates
```

These targets run the existing offline fixtures with isolated output state and
preserve failures. They do not execute hosted jobs, build images, install
dependencies, or publish changes. The aggregate workflow validator retains all
eight suites.

The Composer suite, `scripts/checks/tests/composer-updates-test.py`, also runs
here. It covers discovery, exact pins, same-major bounds, Symfony release lines,
platform preservation, tool/application ordering and consolidated issue errors.
It loads `scripts/checks/tests/recipe-updates-test.py` for Symfony recipe update
regressions. It also runs the extracted package-maintenance phases with mocked
Docker/Git, covering both workflows, failure propagation, empty commits and
summary output. Most cases mock Composer/GitHub; a network-disabled local
package repository also verifies actual Composer solver constraints. From the
repository root on the Docker host with the PHP development service running, or
inside that container, run both suites:

```bash
make test-composer-updates
```

To run one suite separately, enter the PHP development container from the
repository root on the Docker host:

```bash
make bash
```

From the repository root inside the container:

```bash
python3 scripts/checks/tests/composer-updates-test.py ComposerUpdatesTest
python3 scripts/checks/tests/recipe-updates-test.py
```

For focused composite-shell regressions, use the same host/container setup:

```bash
make test-composite-action-shell
make test-composite-action-shell SHELLCHECK=/usr/bin/shellcheck
```

The default is `shellcheck` on the container's `PATH`. An override names one
container executable, not a command with flags. Missing tools and failing tests
fail Make. The complete workflow validator still supplies its pinned ShellCheck
to this suite; the focused target does not replace that CI-equivalent check.

For the complete workflow validation from the Docker host or PHP development
container, run this from the repository root:

```bash
make lint-workflows
```

The target runs in the PHP development container both locally and in CI. It
prepares the actionlint, ShellCheck, action-validator and zizmor releases pinned
in `scripts/checks/workflow-validators.json` in a temporary directory, verifies
their pinned SHA-256 checksums before execution, and removes extracted tools on
exit. Downloaded archives/binaries persist in the ignored
`build/cache/workflow-validators/linux-<architecture>/<sha256>` directory. Every
cache hit is reverified before copying into the temporary tools directory; a
corrupt hit fails explicitly without extraction, execution or redownload. Failed
downloads/checksums never populate the cache; verified downloads are published
atomically. Linux AMD64 and ARM64 are supported; cold downloads require network
access, `curl`, `tar`, and `sha256sum`. Each download uses a ten-second
connection timeout, a sixty-second transfer limit per attempt, and at most three
retries. The retry window is 120 seconds; an attempt started within that window
can finish afterward, subject to its sixty-second transfer limit. Download
timeouts preserve curl's exit status (28), and download or checksum failures
fail the check without caching partial files.

The workflow-validation job restores/saves this directory using `actions/cache`,
keyed by runner OS/architecture and the content hash of the validator script,
manifest reader and JSON manifest, without partial restore keys. The repository
bind mount makes the same relative path available inside the PHP container; no
extra mounts or environment forwarding are needed. Unlike `var/`, `build/` is not
hidden by the PHP container's tmpfs. Warm local `make lint-workflows` runs reuse
the same verified files.

The pinned actionlint does not yet support GitHub's concurrency `queue` key
([upstream pull request](https://github.com/rhysd/actionlint/pull/654)). Before
actionlint runs, `scripts/checks/check-workflow-concurrency.py` checks queue
values at workflow and job scope, rejects duplicate mapping keys, and requires
`cancel-in-progress` to be absent or `false` with `queue: max`. Other queue
expressions are not supported by this compatibility check. Actionlint ignores
only its exact unsupported-key diagnostic and still checks the remaining
workflow syntax and expressions. Remove this compatibility layer when a released
actionlint supports the key.

After metadata validation, `scripts/checks/check-composite-action-shell.py`
parses all local composite actions with PyYAML and sends each Bash/sh `run` body
to the same pinned ShellCheck. Diagnostics identify the action and step; scripts
are never executed. GitHub expressions are replaced with inert placeholders
before shell analysis, so this does not validate their runtime values.
Unsupported shells fail explicitly. Non-composite actions are left to metadata
validation. Real ShellCheck regression fixtures cover syntax, quoting,
expressions and failure propagation. Changes to the checker or fixtures select
workflow checks.

For a focused shell check, run from the repository root on the Docker host with
the PHP development service running, or inside that container:

```bash
make lint-composite-action-shell ACTION_FILE=.github/actions/php-bootstrap/action.yml SHELLCHECK=/usr/bin/shellcheck
```

Both inputs are required and name container paths. `ACTION_FILE` selects one
metadata file; `SHELLCHECK` names one executable without flags. Quote paths
containing spaces. Missing inputs, metadata errors, launch errors and shell
findings fail Make. This command neither downloads a tool nor replaces metadata
validation or the aggregate's pinned ShellCheck. To check several metadata files,
run this target separately for each `ACTION_FILE`, or use `make lint-workflows`
to validate all local actions.

The development image installs pinned PyYAML in `/home/dev/.venv`; existing
development containers need rebuilding to acquire it. Run the existing
`make lint-workflows` target from the repository root on the Docker host after
the updated development image is available.

Release metadata lives in `scripts/checks/workflow-validators.json`, keyed by
`ACTIONLINT`, `SHELLCHECK`, `VALIDATOR` and `ZIZMOR`. Each record contains
`repository`, `tag`, `commit` and a `sha256` object with `amd64` and `arm64`
checksums. Update the tag, verified release commit and both checksums together;
routine version updates need no executable script changes.
`scripts/checks/workflow-validator-pins.py` validates this data for both the
validator and update checker; missing or unknown tool keys, missing fields,
duplicate keys and malformed values fail explicitly before downloads or partial
tool inventory. Both callers require exactly the four tool keys listed above.
Data is never sourced or evaluated as shell code.

Print the validated inventory from the repository root on the Docker host with
the PHP development service running, or inside that container:

```bash
make show-workflow-tool-pins
make show-workflow-tool-pins TOOL_PINS_FILE=scripts/checks/workflow-validators.json
```

Stdout preserves six TSV columns: tool key, tag, repository, commit, AMD64
checksum and ARM64 checksum. Statuses and errors go to stderr. The default
manifest is `scripts/checks/workflow-validators.json`; an explicit empty or
invalid path fails without partial inventory. No upstream lookup or download
occurs.

Offline metadata-only upgrade scenarios in
`scripts/checks/tests/lint-workflows-output-test.py` generate two synthetic
releases per validator for AMD64 and ARM64. They exercise the real inventory,
update checker, manifest reader, downloader, tar extraction and SHA-256 checks
while replacing upstream Git lookups, curl transfers and validator executables.
The scenarios check release-specific execution, cold/warm caches, stale
checksums, corrupt cache entries, tag/commit mismatches and malformed metadata.
They also verify that the release transition changes only the JSON manifest, not
executable scripts. These fixtures do not validate real upstream releases or
execute native ARM64 binaries.

From the repository root on the Docker host or in the PHP development container,
run the aggregate offline checks:

```bash
make test-command-output
```

To run only this suite from the repository root on the Docker host with the PHP
development service running, or inside that container:

```bash
make test-workflow-output
```

Binary SHA-256 checksums remain the execution integrity pins; a source commit
SHA is not a binary checksum. The existing update checker inventories the
manifest and checks for newer stable tags, verifying current tag/commit parity
(including annotated tags). Run all action/tool checks with
`make check-action-updates`, or only these tools from the repository root on the
Docker host with development services running, or inside the PHP container:

```bash
make check-workflow-tool-updates
```

Run the offline discovery regressions from the repository root on the Docker
host with the PHP development service running, or inside that container:

```bash
make test-workflow-tool-updates
```

Tool-only check exit codes are `0` for verified current pins, `1` for updates,
and `2` for missing/malformed pins, tag mismatches, or upstream lookup errors.
Candidates may cross major versions; review compatibility and verify every
platform's release-asset checksum before updating. Validation never updates
tools automatically. Tool update lookups are separate from `lint-workflows`.

Actionlint validates every `.yml` and `.yaml` workflow, including YAML anchors,
aliases, expressions, and job dependencies, with ShellCheck enabled for
supported workflow shell steps. Action-validator separately checks every local
`action.yml` and `action.yaml` against its bundled metadata schema.
Composite-action shell bodies are not checked by these metadata checks. Zizmor
runs offline with `--min-severity low` and the `.github/zizmor.yml`
configuration. It audits workflows and local actions for template injection,
credential persistence, dangerous environment-file writes, and excessive
permissions. A deliberate exception needs an inline `# zizmor: ignore[rule]`
comment with the reason. `.github/zizmor.yml` holds rule-wide settings; it
currently disables only the `self-repository` rule, because local actions use
`./` rather than `$/`. Disable or configure a rule there only with a comment
explaining why. ShellCheck discovers all tracked and non-ignored untracked `*.sh`
files through Git, including root entrypoints, sourced shell integrations,
helpers, and regression tests. Deleted files are excluded, and discovery
failures or an empty inventory fail validation. These scripts are linted, not
executed by ShellCheck. Any `*.sh` change selects the workflow validation job.
Fish scripts are outside ShellCheck's supported languages. See the [testing guide](../doc/TESTING.md#selecting-validation)
for focused local use of the development image's Debian ShellCheck package.

The `Validate GitHub workflows` job is a prerequisite of `ci-summary`; failures,
cancellations, or unexpected skips fail that gate and the final merge gate. An
explicit unaffected-category skip is accepted after successful change detection.
Selected tests and Docker builds depend only on change detection, so they can
start without waiting for workflow validation. `make lint-yaml` remains the
separate Symfony configuration check. Static validation does not replace testing
actual GitHub workflow execution.

### CI change detection [ᐞ](#table-of-contents)

<a id="ci-change-detection"></a>

File: [scripts/ci/ci-detect-changes.sh](ci/ci-detect-changes.sh)

The `changes` job invokes this Bash script on the GitHub runner after checkout.
For a local preview, run from the repository root on the Docker host with the
PHP development service running:

```bash
make ci-detect-changes COLOR=always
make ci-detect-changes BASE_SHA=master HEAD_SHA=HEAD COLOR=always
```

The Make target defaults to `BASE_SHA=HEAD^`, `HEAD_SHA=HEAD` and
`EVENT_NAME=pull_request`. It uses container forwarding, removes its temporary
output file, and does not write a GitHub Summary. Only committed changes are
compared; uncommitted edits are excluded. Colors follow the shared Make policy.

### Local pre-PR check orchestration [ᐞ](#table-of-contents)

<a id="local-pre-pr-check-orchestration"></a>

File: [scripts/make/pre-pr-checks.sh](make/pre-pr-checks.sh)

From the repository root on the Docker host, use `make pre-pr-checks` for the
CI-selected checks:

```bash
make pre-pr-checks
```

Use `make pre-pr-checks-all` for every locally reproducible check:

```bash
make pre-pr-checks-all
```

The selected target uses the CI change selector for the committed
`BASE_SHA...HEAD_SHA` range. Defaults are `HEAD^` and `HEAD`; uncommitted changes
do not affect selection. Empty or uncertain comparisons select all local checks.

The orchestrator sends project checks through existing Make targets to the PHP
development container and keeps Docker/Compose checks on the host. For these
local checks it suppresses timestamped Monolog `deprecation.INFO` records on
stderr; other diagnostics and direct Make target output remain unchanged. It
does not reproduce GitHub-hosted security scans, dependency review, external reporting,
scheduled maintenance, or informational jobs. The all-checks target always
builds both image targets; the selected target builds them when the Docker
category is selected. The host-only build targets can also run individually from
the repository root on the Docker host:

```bash
make docker-build-pre-pr-development
make docker-build-pre-pr-production
```

These commands overwrite `symfony-flex-backend:pre-pr-development` and
`symfony-flex-backend:pre-pr-production` respectively. Both pull base images and
load the build locally; the production target disables cache for the production
stage. Both use Buildx plain progress to avoid interactive redraws through the
output wrapper while retaining build logs and errors. They require Docker Buildx
and registry access and do not start services.

It reads the current working directory's Git repository; it must not change to
the script directory, because offline tests use isolated repositories.
`EVENT_NAME`, `BASE_SHA`, `HEAD_SHA`, and `GITHUB_OUTPUT` are required
environment variables. Empty SHA values are allowed and select full validation.
PRs use a three-dot comparison; pushes and merge groups use two dots. Manual
runs, empty or failed comparisons, quoted paths and unclassified files retain
full validation. Changes to the detector itself also select every check.

Workflow validator and nested test-runner changes select both `workflows` and
`tooling`. The same applies to real dependencies copied into the validator's
output fixtures: the gate scripts, overview/statistics helpers, composite shell
checker and `ci-gates-test.py`. The `tooling` flag enables the configuration
job's `make test-command-output` caller, rather than relying on workflow lint
alone to validate those output contracts. Application tests and image builds
remain unselected for these isolated helper changes.

The script prints changed filenames and descriptive validation labels with their
category keys and `enabled` or `not enabled` status to stdout, including the
derived `configuration` flag. Enabled means eligible to run, not that a check
has run or passed: event rules and prerequisites still apply. The categories are
checks, not types of changed files; conservative fallbacks can enable all
checks. `docker` covers image builds and scans, while `images` covers image pin
and update checks. `configuration` is enabled if any of `runtime`, `composer`,
`yaml`, `compose`, or `tooling` is enabled. Each row references a numbered
reason shown below the checks: an enabled check shows one example triggering
file, a full-validation reason, or the enabled configuration categories. Checks
sharing a reason use the same number. Not enabled means no changed file matched
that check. Example files are not an exhaustive list of triggers; deletion/link
safeguards can also enable documentation checks. The same reasons appear in the
GitHub summary. The core CI job preview groups each job by eligibility, with
matrix variants and key conditions summarized below, including checks
independent of changed files. Empty groups show `None`. It reports eligibility,
not actual execution: conditions on prior results, cancellation, event details,
and upload tokens still apply. Other workflows and individual job steps are not
enumerated. Manual runs and unavailable, failed, empty or quoted-path
comparisons include an explanation for full validation. Git errors remain on
stderr. The script appends the workflow's category flags and aggregate
`configuration` flag as `name=true|false` lines to `GITHUB_OUTPUT`. There is no
aggregate application code flag: each job consumes its own category so unrelated
work can skip. A failed comparison deliberately returns success with full
validation; script execution or output-write failures fail the step. It does not
modify tracked files or contact external services.

Enabled statuses are green and disabled statuses yellow when color is enabled.
The shared `COLOR=auto|always|never` and `NO_COLOR` policy applies; GitHub
Actions defaults to color when `COLOR` is unset. Noninteractive local runs can
set `COLOR=always` explicitly. Machine-readable flags stay plain. When
`GITHUB_STEP_SUMMARY` is set, the script also appends a Markdown table with
green/neutral status icons, not ANSI escape codes. These icons indicate
selection, not passing checks. Summary-write errors warn without changing
selection or hiding output-write failures.

From the repository root on the Docker host with the PHP development service
running, run the isolated detector and gate regressions:

```bash
make test-analyzer-workflow
```

`make lint-workflows` also runs these regressions and explicitly ShellChecks the
detector. Workflow wiring checks cover event inputs and declared output names.

### CI result gates [ᐞ](#table-of-contents)

<a id="ci-result-gates"></a>

The `ci-summary` job calls [`scripts/ci/ci-prerequisite-gate.sh`](ci/ci-prerequisite-gate.sh),
and `ci-result` calls [`scripts/ci/ci-result-gate.sh`](ci/ci-result-gate.sh). Both
run on the GitHub runner after an unconditional checkout, including on schedules
and after failed prerequisites. They do not start a PHP container. Job
conditions, dependencies and environment bindings remain in `main.yml`.

Each script requires the event, change flags and dependency results declared in
its workflow step's `env` mapping. The final gate also requires `REF` for
reporting eligibility. Empty or unknown selection flags cannot authorize skips.
The scripts source [`ci-gate-common.sh`](ci/ci-gate-common.sh) relative to their
own location, so they do not depend on the caller's working directory. The
helper shares strict result comparisons, the `true`/success and `false`/skipped
predicate, display labels and error annotation formatting. The shared job
overview also sources this helper for its labels. Scheduled-job rules and
explanations remain specific to each gate.

Result logs go to stdout with aligned plain-language outcomes and explanations
for skipped or unexpected results. The final gate puts unexpected results first
in both logs and the summary. Raw workflow results still drive validation;
formatting does not change gate decisions. Failed comparisons emit an
`::error::` annotation on stderr identifying the check, expected result and
actual result. Invalid selection flags report the expected boolean values,
actual flag and job result. Empty values stay visible as `''`; annotation data
escapes percent signs and line breaks. The gates still stop at the first invalid
outcome. If `GITHUB_STEP_SUMMARY` is nonempty, each script appends its Markdown
table before validating results. Summary-write errors produce a warning without
changing the gate's result. The scripts exit zero only for the expected job
outcomes; invalid inputs, unexpected results, or a missing helper fail. They do
not access the network or modify application files. Changes to any of these
scripts select workflow validation.

The draft guard also explains its intentional failure in logs and the job
summary. Its exit status remains nonzero even when summary publication fails.
Marking a PR **Ready for review** starts fresh validation; dependent PRs should
remain draft until they are next in line.

From the repository root on the Docker host with the PHP development service
running, run the focused offline gate and workflow-output regressions:

```bash
make test-ci-gates
make test-analyzer-workflow
make test-workflow-output
```

`make lint-workflows` runs the gate regressions and explicitly ShellChecks all
three scripts. These checks do not execute hosted GitHub jobs.

### CI test report processing [ᐞ](#table-of-contents)

<a id="ci-test-report-processing"></a>

File: [scripts/ci/ci-test-reports.py](ci/ci-test-reports.py)

The test job runs this Python standard-library helper inside the PHP development
container, from the repository root. Three subcommands preserve separate CI
steps: `validate-junit` requires a parseable `build/logs/junit.xml` with a
`testsuites` root and a `testsuite` child before PhpMetrics runs. Every suite,
including nested suites, must have nonnegative integer `tests`, `assertions`,
`failures`, `errors` and `skipped` counts. `verify` requires nonempty Clover,
JUnit, coverage HTML and PhpMetrics HTML files and validates both XML reports.
Clover must have a `coverage` root and `project/metrics` with nonnegative
integer `statements` and `coveredstatements`; covered statements cannot exceed
total statements. Zero counts and JUnit reports containing test failures are
valid. Every invalid required file gets an error annotation and verification
fails; HTML contents are not parsed. `summary` prints the PHPUnit totals and
optional line coverage as Markdown.

The helper reads existing reports without generating or modifying them.
Successful operations exit zero; missing, malformed or unusable inputs exit
nonzero with error annotations on stderr. `verify` lists every missing/empty
report. `summary` writes only Markdown to stdout; CI redirects this stream on
the runner to `GITHUB_STEP_SUMMARY`, rather than passing a runner-only file path
into the container. Only the informational summary step is non-blocking.

From the repository root on the Docker host with the PHP development service
running and reports already generated by `make run-tests-php` and
`make phpmetrics`, choose the check matching your purpose:

| Command | Purpose |
| --- | --- |
| `make validate-junit-report` | Validate JUnit input for PhpMetrics |
| `make verify-test-reports` | Verify all required test and PhpMetrics reports |
| `make test-report-summary` | Print PHPUnit totals and coverage as Markdown |

For example, verify the complete set of existing reports:

```bash
make verify-test-reports
```

The same targets work from the repository root inside the PHP development
container. They do not run tests or generate reports. Make statuses stay on
stderr, so `make test-report-summary` retains Markdown-only stdout. All three
targets fail on helper errors; the existing CI summary step remains
informational and non-blocking.

For isolated report fixtures and workflow wiring regressions, without generating
application reports, use the same repository-root and container setup:

```bash
make test-analyzer-workflow
```

`make lint-workflows` includes these regressions. Helper changes select workflow
validation plus the complete PHP analyzer and test jobs, including report
production.

### Docker multi-platform image helper [ᐞ](#table-of-contents)

<a id="docker-multi-platform-image-helper"></a>

File: `scripts/docker/docker-images.sh`

This script uses Docker on the host machine, so run it from the host (not inside
the `php` container). Use these Make targets:

```bash
make docker-image-check-updates   # all external Dockerfile images
make docker-image-digest          # asks IMAGE
make docker-image-verify-pins
make docker-builder-platforms
make docker-setup-qemu            # asks PLATFORMS
make docker-build-platform        # asks PLATFORM, DOCKERFILE, TARGET, TAG
make docker-build-multi-platform  # asks PLATFORMS, DOCKERFILE, TARGET, TAG, BUILDER
```

Missing values are asked interactively. Values can also be given as Make
variables, for example `make docker-image-digest IMAGE=php:8.5.13-fpm-trixie`.
In a non-interactive shell, required values without defaults must be given as
variables.

Digest lookup and pin verification require at least two distinct runnable
platforms in an image index. Pin verification covers external `FROM` and
`COPY --from` images in the root PHP, nginx and MariaDB Dockerfiles, skipping
local build stages, numeric copy stages and `scratch`. Continued instructions
are reported at their starting line. It also requires tagged digests to match
their current tag; digest-only references warn because parity cannot be checked.
Empty and single-platform indexes fail with an explicit diagnostic instead of
being accepted as multi-platform.

Check a single image with
`make docker-image-check-updates IMAGE=php:8.5.13-fpm-trixie`, or run
`make docker-image-check-updates` to check external `FROM` and `COPY --from`
images in the root and `docker/*/Dockerfile*` Dockerfiles.

The checker uses public Docker Hub and GHCR tags via `curl` and `jq`, and Docker
with buildx to resolve update digests. GHCR tag discovery uses an anonymous pull
token. It reports the latest stable full semantic version, including major
upgrades, while preserving the exact variant suffix and optional `v` prefix.
Floating, unversioned and prerelease tags are explicitly skipped. Other
registries are not supported. Exit status is `0` when there are no updates or
errors (explicit skips are allowed), `1` for available updates or errors, or
`69` for missing tools. Results are grouped under Dockerfile headings, with
shared images shown in each matching group but checked only once. An `IMAGE`
input with no matching file has its own labeled group. Each update includes a
copyable `tag@sha256:digest` pin and supported platforms. The digest is
inspected directly and must identify an index with at least two distinct
runnable platforms; single-platform images and failed digest lookups fail the
check explicitly. No files, images or running services are changed. Review
compatibility and required platform support separately before updating pins.
Dockerfile discovery supports backslash-continued instructions, including
intervening comments and blank lines. Repeated pagination URLs fail explicitly,
including cycles spanning multiple pages. Update labels are yellow and
up-to-date labels are green; set `NO_COLOR=1` to disable colors.

To apply stable minor/patch updates within the current major version and refresh
digests, run `make docker-image-update-pins` from the repository root on the
Docker host. This reuses discovery and registry validation, preserves variants
and existing platforms, and changes only existing tagged digest pins. Non-semver
tags receive digest refreshes only; unpinned references are reported and left
untouched. All registry lookups finish before any files are edited. It accepts
neither `IMAGE` nor options. Exit `0` means pins were resolved and any updates
applied; errors return nonzero (`64` for invalid input, `69` for missing tools).
It never commits, pushes, builds images or recreates services. The [maintenance
workflow][image-maintenance] uses this command daily at 04:17 and 16:17 UTC on
`master` and on manual dispatch. Successful default-branch push CI also runs
maintenance when no successful image update job has completed in 12 hours. The
read-only `scripts/docker/check-image-maintenance-fallback.sh` guard checks
paginated run/job history and fails on API errors. It creates or updates the
same maintenance PR per base branch only when a diff exists. It authenticates
registry pulls before bootstrap and runs helper regressions in the lightweight
`maintenance` PHP target through Compose. PR authentication prefers a short-lived
repository-scoped App token, then a configured PAT. Missing credentials fail
before bootstrap; `GITHUB_TOKEN` cannot push workflow changes or trigger PR CI.
`make lint-workflows` runs `scripts/docker/tests/docker-image-workflow-test.py`
for offline authentication, scheduling, fallback, bootstrap and PR-output checks.

[image-maintenance]: ../doc/GITHUB_WORKFLOWS.md#security-and-maintenance-workflows

Use `make docker-image-check-updates` for a strict check that fails when an
update is available or a check fails. All image results are reported before
exiting. Make uses its own nonzero exit status rather than preserving the
script's code. Run from the repository root on the Docker host:

```bash
make docker-image-check-updates
```

To reproduce CI's advisory policy, run from the repository root on the Docker
host:

```bash
make docker-image-check-updates-advisory
```

Confirmed updates return zero with warnings; GitHub Actions also receives
warning annotations and a maintenance summary with version transitions, verified
pins and platforms. The summary includes major upgrades and explicit current,
skipped and failed results. Core CI's existing daily/manual version check owns
this read-only report; the independent automatic update workflow does not repeat
it. Major upgrades require manual review and never enter automatic minor/patch
PRs. Lookup and invalid update-pin errors remain nonzero, even alongside
confirmed updates. Unknown or repeated update-check options return `64`. The
default script and Make policy is unchanged.

`make docker-check-php-minor` runs the read-only part of the PHP readiness job from
the repository root on the Docker host. It checks the next stable minor against
the project's existing Composer lockfiles in a temporary development image. No
candidate and compatibility blockers return zero; registry or incomplete checks
return nonzero. The workflow adds `--prepare` to write the PHP pin and Composer
metadata only after the checks pass; the script itself never opens a PR. Build
failures report compiler diagnostics when available. Actions and the routine
update PR share readiness evidence with different prominence; missing reports are
explicitly unavailable. See the [workflow guide][image-maintenance] for what the
result means.

The readiness target uses a unique temporary image tag, removing the image when
finished; build cache may remain. It neither starts shared services nor passes
`--prepare`. With Docker, buildx, `jq` and `curl` available, run from the
repository root on the Docker host. Choose the readiness check or the
image-specific advisory check as needed:

```bash
make docker-check-php-minor
make docker-image-check-updates-advisory IMAGE=php:8.5.13-fpm-trixie
```

Registry inspection retries transient errors up to three attempts, with 10 and
20 second delays. The first `429` error prints a notification to authenticate
with `docker login docker.io` or wait for the quota to reset, before retrying.
Persistent errors still fail. In CI, authenticate with credentials from CI
secrets before running this command. Retry diagnostics stream immediately to
stderr rather than waiting for the grouped result. During the wait, progress is
printed every five seconds with the next attempt number and remaining delay.
Rate-limited waits also remind users to press `Ctrl+C` and run
`docker login docker.io`.

The `Check Docker image versions` CI job runs alongside linting and is required
by `ci-summary`. Updates alone are advisory on every event; lookup,
pin-validation and regression failures still block merging. Tests and Docker
builds start independently after change detection. The image-update job runs the
helper regression tests first. Configure optional `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` repository secrets (a read-only Docker Hub access token) to
authenticate registry inspection. Both secrets must be present or both absent.
Fork pull requests and repositories without these secrets use anonymous requests
with an explicit notice. The job logs out even if the check fails.

Run the helper's regression tests without registry access from the repository
root, either on the host or inside the development container. Make runs the
tests inside the PHP container with mocked Docker and registry commands:

```bash
make test-docker-images
```

The root `Dockerfile` defaults to the `production` target. Use
`TARGET=development` to build the development image instead. Dockerfiles with an
unnamed final stage do not prompt for a target and use Docker's final stage by
default. Use `TARGET` explicitly to select a named intermediate stage.

See [Docker multi-platform images](../doc/DOCKER_MULTI_PLATFORM.md) for details.

---

[Back to previous](../README.md)
