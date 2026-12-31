# What is this?

<a id="what-is-this"></a>

This guide explains what GitHub Actions checks, when each workflow runs, and
where to look when a run fails. Start with the event tables; use the graphs and
job reference when maintaining CI.

Workflow YAML in `.github/workflows/` is the source of truth for execution.
[Required checks and branch protection](REQUIRED_CHECKS.md) owns merge policy and
GitHub settings; this guide does not replace it. Nothing here deploys the
application or publishes application images.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Quick start](#quick-start)
    * [When workflows run](#when-workflows-run)
    * [Core CI execution](#core-ci-execution)
      * [Choosing the validation path](#choosing-the-validation-path)
      * [Job dependency graph](#job-dependency-graph)
      * [Job reference](#job-reference)
      * [Gates and cancellation](#gates-and-cancellation)
    * [Containers and test setup](#containers-and-test-setup)
    * [Security and maintenance workflows](#security-and-maintenance-workflows)
      * [AI conflict resolution](#ai-conflict-resolution)
      * [Automatic PR rebasing](#automatic-pr-rebasing)
      * [Overlapping dependency updates](#overlapping-dependency-updates)
      * [CVE remediation](#manual-cve-remediation)
      * [Composer package updates](#composer-package-updates)
      * [Symfony recipe updates](#symfony-recipe-updates)
    * [Reports and artifacts](#reports-and-artifacts)
    * [Reproducing checks locally](#reproducing-checks-locally)
    * [Troubleshooting](#troubleshooting)
    * [Maintaining this guide](#maintaining-this-guide)

## Quick start [ᐞ](#table-of-contents)

<a id="quick-start"></a>

Open the repository's **Actions** tab, choose a workflow, then open its run. The
run graph shows job status; selecting a job opens its step logs. The run summary
contains downloadable artifacts and any generated summaries. Security analysis
results are also available under **Security > Code scanning**.

Each workflow publishes a run overview with its relevant checks and outcomes.
Core CI also publishes job-specific tables for its checks, analyzers, tests,
image builds and scans, and external reporting. The daily vulnerability scan
publishes one overview per image target. These overviews describe their own run,
not the status of other workflows. Job tables report prior step outcomes,
including skips after a failure. Their headings identify the workflow or job
and, for image scans, the target. Tables use plain-language labels such as
**Passed**, **Failed**, **Cancelled** and **Skipped**, with failed or
unrecognized results listed first. Event labels distinguish pull requests,
scheduled runs, manual runs and merge queues. "Status at summary time" is the
job status at publication time, not a claim that every step passed; steps with
`continue-on-error` can fail while it remains successful. Later cleanup failures
are not included. Shared overviews use ✅ when reported checks succeeded or were
explicitly marked **Skipped (expected)**, ⚠️ for failed, unrecognized or
advisory results needing attention, and ➖ for other skips. Valid token
availability and SARIF eligibility are informational; their corresponding steps
must still succeed or be explicitly marked as expected skips. A skip is not
assumed to be intentional; inspect the table and gate explanations. Attention
opens a collapsed overview even if the prior job status is successful. These
indicators describe only the reported inputs, not the final job status or
third-party findings. The Core CI result separately marks whether required gate
inputs match their expected outcomes, including approved skips. Reporting shows
token availability separately from upload outcomes, and core image scans show PR
SARIF eligibility separately from generation and upload. Consult step logs,
annotations and artifacts for findings and detailed results. A skipped or
cancelled job may not publish an overview. Publishing an overview is
informational and does not change validation results. Job overviews use
`scripts/ci/ci-workflow-overview.sh` from the checkout; if checkout fails, they
cannot be rendered. External reporting instead writes its skip reason when
neither upload token is available.

The prerequisite and final-gate step logs use the same result labels and
explanations as their summary tables. Skipped checks include the applicable
change-selection or event reason, even when no summary file is available. The
final gate lists unexpected results first. Native tool diagnostics and GitHub
error annotations are unchanged. Draft checks explain their intentional failure
in both logs and the run summary. Keep dependent PRs draft until they are next in
line, then choose **Ready for review** to trigger fresh validation.

The Docker image-update overview marks the credential check as an expected skip
when its event is ineligible for authentication. A successful check indicator
does not mean all images are current; the separate update report identifies
advisory findings.

Gitleaks normally publishes its own success or findings summary. Its separate
job overview is omitted on success to avoid duplication, but remains available
for failed or skipped scans when the checkout and summary step can run. Some
successful no-commit push events do not produce an action summary; inspect the
job status and logs in that case.

For pull requests, start with the **Checks** tab:

* Wait for `Validate CI result` and `dependency-review`, the two required
  checks. The first summarizes core CI; the second is a separate workflow.
* If the aggregate gate fails, inspect the failed upstream job, not just the
  aggregate's final `test` command.
* Markdown-only PRs intentionally skip application tests and image builds. A PR
  title or body edit repeats the selected validation.
* A green PR does not imply the daily image scan or external uploads ran. The
  scan has separate triggers; uploads require tokens, and Markdown-only PRs skip
  reporting. Eligible reporting is enforced by the core gate.

To run a workflow manually, select it under **Actions > Run workflow**, choose
the branch and confirm. Only workflows with `workflow_dispatch` expose this
button. A manual run executes real jobs; it is not a dry run.

## When workflows run [ᐞ](#table-of-contents)

<a id="when-workflows-run"></a>

PR means a pull request targeting **any branch**, including a stacked PR's
parent. A push means a push to `master`; pushes to feature branches alone do not
trigger these push filters. Maintenance workflows can react to core CI completion.

| Workflow and source | Automatic events | Manual |
| --- | --- | --- |
| [CI][ci] | PR, push, merge group, daily | Yes |
| [Dependency Review][dependency-review] | PR, merge group | No |
| [CodeQL][codeql] | PR, push, weekly | Yes |
| [Scorecard][scorecard] | Push, weekly, protection rule | Yes |
| [Vulnerability Scan][vulnerability-scan] | Daily | Yes |
| [Update Docker image pins][docker-image-updates] | Twice daily; default-branch CI fallback; PR recovery | Yes |
| [Update GitHub Action pins][action-updates] | Daily | Yes |
| [Prepare CVE fix pull request][cve-remediation] | Failed scheduled/manual default-branch security scans; CI recovery on generated PRs | Yes |
| [Update Composer packages][composer-updates] | Twice daily; CI recovery on generated PRs | Yes |
| [Update Symfony recipes][symfony-recipe-updates] | Daily | Yes |
| [Rebase pull requests][auto-rebase] | Push to master, CI completion, hourly | Yes; API dispatch |
| [Resolve pull request conflicts][resolve-pr-conflicts] | After PR rebase completion | Yes; one PR targeting master |

[ci]: ../.github/workflows/main.yml
[dependency-review]: ../.github/workflows/dependency-review.yml
[codeql]: ../.github/workflows/codeql.yml
[scorecard]: ../.github/workflows/scorecard.yml
[vulnerability-scan]: ../.github/workflows/vulnerability-scan.yml
[docker-image-updates]: ../.github/workflows/docker-image-updates.yml
[action-updates]: ../.github/workflows/action-updates.yml
[cve-remediation]: ../.github/workflows/cve-remediation.yml
[composer-updates]: ../.github/workflows/composer-updates.yml
[symfony-recipe-updates]: ../.github/workflows/symfony-recipe-updates.yml
[resolve-pr-conflicts]: ../.github/workflows/resolve-pr-conflicts.yml
[auto-rebase]: ../.github/workflows/auto-rebase.yml

Core CI, Dependency Review and CodeQL handle PR `opened`, `synchronize` (new
commits), `reopened`, `edited`, `ready_for_review` and `converted_to_draft`
events. Title, body and base changes all trigger `edited`, so even metadata-only
edits repeat selected checks. Drafts skip substantive checks, but both required
jobs run briefly and fail deliberately to prevent skipped checks from satisfying
branch protection. Marking a PR ready triggers fresh validation; conversion to
draft cancels superseded runs within each workflow's concurrency group. Runs
triggered before the updated workflow reaches the PR's base may still use the
old behavior. Both core CI and Dependency Review handle
`merge_group: checks_requested` for merge-queue validation. Scorecard also
handles `branch_protection_rule` events.

Draft status alone does not disable GitHub Actions, and there is no documented
repository-wide draft-PR switch. This behavior is configured in the workflows;
see [GitHub's event documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)
and [required-check guidance](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks#handling-skipped-but-required-checks).

All cron times below are **UTC**, not local time. GitHub schedules run on the
default branch and may be delayed or dropped; they are not exact-time guarantees.
Core CI and image scans avoid the start of the hour to reduce exposure to
[periods of high Actions load](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule);
off-hour schedules can still be delayed or dropped. Docker pin and Composer
package maintenance each run twice daily to provide a second opportunity if a
scheduled event is missed. Both runs perform full discovery and may refresh an
existing PR; the second run is not conditional on the first run's outcome and
cannot guarantee recovery from failures.

| Workflow | Schedule | Work performed |
| --- | --- | --- |
| CI | Daily, 00:23 (`23 0 * * *`) | Dependency advisories, image updates |
| Docker pins | Daily, 04:17 and 16:17 | Image PR<br>PHP check<br>Recovery |
| Vulnerability Scan | Daily, 12:37 (`37 12 * * *`) | Both image builds/scans |
| CodeQL | Monday, 03:30 (`30 3 * * 1`) | GitHub Actions analysis |
| Scorecard | Friday, 09:29 (`29 9 * * 5`) | Supply-chain assessment |
| Action updates | Daily, 06:17 (`17 6 * * *`) | Action PR<br>Tool report |
| Composer packages | Daily, 05:43 and 17:43 | Package PR<br>Major issue |
| Symfony recipes | Daily, 06:13 (`13 6 * * *`) | Recipe PR<br>Conflict issues |
| PR rebasing | Hourly, at :41 (`41 * * * *`) | Reconcile eligible PR branches |

Core CI's schedule also runs its two aggregate gates to validate the periodic
results. It does **not** run PHPUnit, PHP analyzers or the core image-build
matrix. A manual CI run, unlike a scheduled one, runs full validation even when
the selected branch changes only Markdown, but skips external reporting.

## Core CI execution [ᐞ](#table-of-contents)

<a id="core-ci-execution"></a>

### Choosing the validation path [ᐞ](#table-of-contents)

<a id="choosing-the-validation-path"></a>

This decision graph applies only to [core CI](../.github/workflows/main.yml). Other
workflows retain their own triggers.

```mermaid
flowchart TD
    Event["Core CI event"] --> Schedule{"Scheduled run?"}
    Schedule -->|Yes| Periodic["Security advisories + image updates"]
    Periodic --> Gates["Prerequisite gate + final gate"]
    Schedule -->|No| Changes["Detect changed files"]
    Changes --> Known{"Known, nonempty diff?"}
    Known -->|Yes| Selected["Affected categories + Gitleaks"]
    Selected --> Gates
    Known -->|No| Full["Full checks + analyzers + tests + image builds"]
    Full --> Gates
```

PRs, pushes and merge groups select checks from the complete event diff. PR
comparisons use the merge base; pushes and merge groups compare event base/head
directly. Rename detection is disabled, so both old and new paths contribute;
moving PHP to Markdown still selects PHP checks and tests. Mixed changes take
the union of affected categories. Selected analyzers and PHPUnit run their
complete existing suites, not only changed files.

The local `make ci-detect-changes` preview labels each check and its CI category
key. `enabled` means eligible to run, not a result or a guarantee: event rules
and prerequisites still apply. `docker` covers image builds and scans; `images`
covers pin verification and update checks. The derived `configuration` category
is enabled when any of `runtime`, `composer`, `yaml`, `compose`, or `tooling` is
enabled. Conservative fallbacks can enable checks without a corresponding
changed file. The preview also lists core CI jobs and matrix variants;
eligibility assumes the workflow starts and does not guarantee execution.
Prerequisite results, cancellation, event details, and optional reporting tokens
still matter. Other workflows and individual steps are not enumerated.

Workflow YAML keeps event rules, step conditions, environment bindings, actions
and artifact contracts. Executable shell logic lives in named Bash scripts under
`scripts/ci/`; single-command callers replace inline command sequences,
conditionals and pipelines. Core commands, reporting, job overviews and
standalone/bootstrap phases are listed in the [scripts guide](../scripts/README.md#directory-layout).
The workflow regression suite rejects multiline shell bodies and compound
commands in workflows and local actions. Read-only checkout precedes draft
rejection and reporting-token selection so those scripts are available; missing
tokens still skip container setup, artifact downloads and uploads.

| Changed inputs | Selected validation |
| --- | --- |
| Markdown or lint configuration | Markdown lint, skill/link checks |
| Removed link targets or doc checker | Skill/link checks |
| Repository hook configuration | AI metadata checks, tooling regressions |
| App PHP, views, locales, public files | Runtime, PHP, PHPUnit, builds |
| Migrations and `config/` | Runtime, PHP, PHPUnit, builds; YAML lint |
| Tests, PHPUnit/report configuration | PHP, PHPUnit/report producers |
| Analyzer configuration/dependencies | PHP; tool dependency audits |
| Root Composer/Flex files | Composer, runtime, YAML, audit, PHP, tests |
| PHP/database runtime, env, Compose | Runtime, Compose, PHP, PHPUnit, builds |
| nginx, dev shell, Dev Container | Compose, tooling regressions, builds |
| Other workflows and validators | Workflow checks; selected output tests |
| Image helper and regressions | Pins/updates, helper and output regressions |
| Other scripts and tooling metadata | Offline tooling regressions |
| Any `*.sh` file | Workflow checks, in addition to the path's checks above |
| Shared execution inputs or unclassified paths | Full validation |

Here PHP means both analyzer jobs; builds mean both application image targets.
When repository hook JSON exists, every changed-file run also selects
documentation checks because a hook script can live anywhere in the repository.
Root Composer/Flex changes also select builds. Symfony YAML lint applies to YAML
files under `config/`, not workflow or translation YAML. Dockerfile edits also
select image pin/update checks. Tool Composer manifests/locks select dependency
audits; report/test tools also select PHPUnit and report producers. Image-helper
and helper-test changes select tooling checks as well as image checks, so
`make test-command-output` validates their output consumers. Passing the helper
suite alone does not verify group headings or scenario-count expectations in the
output-contract tests. Workflow validator changes, its nested test runner and
the real helpers copied into its output fixtures also select `tooling`, so their
isolated output contracts run through the configuration job. This includes the
gate scripts, overview/statistics helpers, composite shell checker and
`ci-gates-test.py`. Ordinary workflow-only changes retain workflow validation
without selecting application tests or builds. The Compose category runs
[`ci-validate-compose.sh`](../scripts/ci/ci-validate-compose.sh) on the runner to
validate development, local production, CI and Dev Container overrides. It also
parses `.devcontainer/devcontainer.json` inside the PHP container using Python's
standard JSON parser. Keep that file strict JSON (without comments or trailing
commas); no JSONC parser is installed. These checks validate syntax and merged
Compose configuration, not the Dev Container schema or actual IDE attachment.
The script stops at the first failing command and preserves its exit status;
changes to it select Compose validation and workflow regressions.

Shared inputs include `Makefile`, the root `Dockerfile`, `.dockerignore`,
`main.yml`, `scripts/ci/ci-detect-changes.sh`, local composite actions, and shared
command/routing/report wrappers. Changes there can affect many job contracts, so
they deliberately retain full coverage. The `changes` job calls
[`scripts/ci/ci-detect-changes.sh`](../scripts/ci/ci-detect-changes.sh), whose case
list is authoritative; new paths must be classified before they can safely skip
checks.

Manual runs, empty/failed comparisons and unclear Git-quoted filenames also
retain full validation. Gitleaks stays enabled for every non-scheduled
validation event; separate security workflows keep their own policies. Daily
dependency-security and image-update checks remain enabled even without file
changes.

PR edits trigger fresh validation, including edits that change the base. Wait
for the new required checks against the updated base before merging. Rerunning
an old run reuses its original event and is not a substitute for validation
against a changed base. The updated workflow must be present on the PR's base.

### Job dependency graph [ᐞ](#table-of-contents)

<a id="job-dependency-graph"></a>

Arrows show `needs` relationships, **not** an instruction to run jobs serially.
Grouped boxes represent jobs sharing the same dependency. This is the full
validation path; the event rules above decide which jobs actually run.

```mermaid
flowchart TD
    Changes["changes: Detect changed files"]
    Independent["gitleaks"]
    Statistics["statistics: informational summaries"]
    Documentation["lint-documentation + lint-workflows (when affected)"]
    Checks["lint-configuration + security-check"]
    Images["docker-image-verify-pins + docker-image-check-updates"]
    Analyzers["lightweight-analyzers + static-analyzers matrix"]
    Tests["test: PHPUnit tests"]
    DevelopmentBuild["docker-build-development"]
    ProductionBuild["docker-build-production"]
    DevelopmentScan["docker-scan-development: Trivy"]
    ProductionScan["docker-scan-production: Trivy"]
    Prereq["ci-summary: Validate CI prerequisites"]
    Final["ci-result: Validate CI result"]
    Report["report: External reporting (PRs + master pushes)"]
    Changes --> Checks
    Changes --> Documentation
    Changes --> Images
    Changes --> Analyzers
    Changes --> Tests
    Changes --> DevelopmentBuild
    Changes --> ProductionBuild
    Changes --> DevelopmentScan
    Changes --> ProductionScan
    DevelopmentBuild --> DevelopmentScan
    ProductionBuild --> ProductionScan
    Changes --> Prereq
    Independent --> Prereq
    Documentation --> Prereq
    Checks --> Prereq
    Images --> Prereq
    Analyzers --> Prereq
    Changes --> Final
    Prereq --> Final
    Analyzers --> Final
    Tests --> Final
    DevelopmentBuild --> Final
    ProductionBuild --> Final
    DevelopmentScan --> Final
    ProductionScan --> Final
    Prereq --> Report
    Tests --> Report
    Report --> Final
```

Tests and image builds start after successful change detection, **without
waiting for prerequisite checks**. This gives earlier feedback but can spend
compute even if lint or security checks subsequently fail. External reporting
waits for successful tests and the prerequisite gate. Eligible reporting must
succeed for the final merge gate to pass. Dependency Review is separate from
this graph and is required too.

The informational statistics job runs independently. The final gate does not
wait for it or consume its result; statistics remain visible in their own job
summaries, which may finish after the required gate.

### Job reference [ᐞ](#table-of-contents)

<a id="job-reference"></a>

The IDs below are the YAML keys, useful when reading `needs` and conditions.
Display names appear in GitHub's run graph and logs.

| Job ID | Responsibility |
| --- | --- |
| `changes` | Select independent validation categories from changed paths |
| `lint-documentation` | Markdown, AI metadata, hook configuration and links |
| `lint-workflows` | Workflow syntax, shell, security and action metadata |
| `gitleaks` | Scan for committed secrets |
| `lint-configuration` | Composer, runtime, YAML, routing and Compose checks |
| `security-check` | Symfony security checker and `make check-security` |
| `docker-image-verify-pins` | Verify pins and tag/digest parity |
| `docker-image-check-updates` | Helper regressions and advisory update lookup |
| `statistics` | Informational project, license and Docker builder summaries |
| `lightweight-analyzers` | CodeSniffer, ECS, PHPLint, Parallel Lint, PHPLoc |
| `static-analyzers` | Separate Psalm, PHPStan and PHP Insights matrix jobs |
| `test` | PHPUnit, coverage and PhpMetrics reports |
| `docker-build-*` | Build and archive each image |
| `docker-scan-*` | Scan each matching image |
| `ci-summary` | Validate expected prerequisite results |
| `report` | Coveralls/SonarCloud uploads; eligible job must succeed |
| `ci-result` | Validate the combined core CI result |

Gitleaks and informational statistics run independently of change detection. All
other check jobs depend on successful selection (except the two periodic checks
on schedules). Markdown-only changes run documentation checks and Gitleaks;
unrelated workflow, application, analyzer, security and image jobs skip.

`lint-workflows` runs actionlint with ShellCheck, zizmor security auditing,
local composite-action schema validation and offline tooling regressions.
ShellCheck discovers all tracked and non-ignored untracked `*.sh` files, including
entrypoints, sourced helpers, and tests; deleted files are excluded. Any `*.sh`
change selects workflow validation, in addition to its other affected checks.
Ignored dependencies are not added to the lint inventory.

Composite Bash/sh steps are parsed with PyYAML and checked individually using the
pinned ShellCheck, with action/step diagnostics. These checks do not execute
scripts; GitHub expressions become inert placeholders for shell analysis.
Unsupported shells fail explicitly, and metadata validation still covers
non-composite actions.

Validator downloads are cached under `build/cache/workflow-validators`, shared
through the repository mount. Cache keys include OS, architecture and script hash;
individual files use platform/checksum keys and are reverified on every hit
before extraction or execution. Corrupt cached files fail validation explicitly;
failed downloads never populate the cache. `make lint-yaml` checks Symfony
configuration, not GitHub workflows.

Cold validator downloads allow ten seconds to connect and sixty seconds per
attempt, with at most three retries within a 120-second retry window. A final
attempt may finish after that window, within its per-attempt limit. Timeouts
fail validation with curl's exit status; partial downloads are not cached.

Core CI uses depth-one checkouts for ordinary validation, Docker builds/scans
and result gates. Full history is retained only for change detection (base/head
comparisons), Gitleaks (history scanning), project statistics (PR merge-base
comparisons), lightweight analyzers (`parallel-lint --blame` diagnostics), and
external reporting (SonarCloud SCM analysis). Reporting checks out the tested SHA
before selecting uploads. All checkouts disable credential persistence.

If a core CI checkout fails, the job waits 30 seconds and retries it once with
the same inputs. A failed retry still fails the job. The checkout action also
has its own internal fetch retries; this additional retry cannot prevent longer
outages or failures before the checkout step starts.

Before cleanup, all PHP-bootstrap consumers in core CI, the standalone Action
update checker and Docker image PR maintenance run failure-only container
diagnostics. The reporting job omits these when bootstrap was skipped.
[`ci-failure-diagnostics.sh`](../scripts/ci/ci-failure-diagnostics.sh) lists only
the current CI Compose project's PHP containers and prints allowlisted status,
exit code, OOM flag and health status. It limits output to five containers, uses
ten-second Docker-command timeouts and has a two-minute step timeout. Raw logs,
health-check output, environment and full inspection data are never printed;
sensitive data is excluded rather than heuristically redacted. Diagnostic
failures are explicit and cleanup still runs unconditionally.

Selected configuration checks and lightweight tools have separate steps sharing
their job's bootstrap. Later checks still run after earlier check failures if
bootstrap succeeded and the job was not cancelled; failed, skipped or cancelled
bootstrap prevents these checks from running. Each failure remains blocking, and
container cleanup still runs unconditionally. Commands within a single check
retain fail-fast behavior. Analyzer matrices use `fail-fast: false`, so one
failing variant does not cancel the others. Image builds and scans use separate
jobs for each target. The analyzer matrix declares Make targets, not shell
commands. Its fixed `scripts/make/make.sh` invocation receives the target through
a quoted environment variable, preserving one argument and the analyzer's failure
status.

Each image scan waits for its corresponding build to succeed and downloads its
Docker image archive; scans do not rebuild or publish images to a registry. Core
CI tags each local image as
`symfony-flex-backend:ci-<github.sha>-<development|production>`. The SHA is the
workflow's tested revision (the merge revision for PR events); branch names are
not included, so their length or characters cannot invalidate the tag. Archives
expire after one day. Separate build and scan checks distinguish build failures
from vulnerability findings. Trivy still rejects fixable `CRITICAL` and `HIGH`
OS and library vulnerabilities. The scheduled/manual `vulnerability-scan.yml`
workflow keeps its existing build-and-scan jobs.

On same-repository PRs, each core image scan also generates and uploads SARIF to
Code scanning using the corresponding `trivy-development` or `trivy-production`
category. The scan job has `security-events: write` for this upload; fork PRs
and other events do not upload SARIF. The blocking scan runs first and retains
its existing policy. SARIF generation and upload still run after a failed
blocking scan when the image download succeeded and the run was not cancelled. A
generation or upload failure fails the scan job and final gate; SARIF generation
itself does not fail merely because findings exist. The PR report is restricted
to the same fixable `CRITICAL,HIGH` findings as the blocking scan.

### Gates and cancellation [ᐞ](#table-of-contents)

<a id="gates-and-cancellation"></a>

`ci-summary` checks every prerequisite result. `ci-result` checks change
detection, the prerequisite gate, both analyzer jobs, PHPUnit, both Docker
builds, both scans and external reporting. Selected jobs must succeed; a skip is
accepted only after successful detection explicitly emits `false` for that
category, or under the existing schedule policy. Unknown or empty selection
outputs fail the gates. Reporting must succeed on PRs and `master` pushes when
tests are selected; it must skip on schedules, manual runs, merge groups and
test-unaffected changes. A skipped job is not general permission to merge.

Failed comparisons produce error annotations naming the check, expected result
and actual result. Invalid selection flags report the accepted boolean values
and received flag, including empty values. Gates remain fail-fast; diagnostic
messages do not relax any acceptance rule.

Both jobs check out the workflow revision before running their Bash gate:
[`ci-prerequisite-gate.sh`](../scripts/ci/ci-prerequisite-gate.sh) and [`ci-result-gate.sh`](../scripts/ci/ci-result-gate.sh).
They share the strict selection predicate in [`ci-gate-common.sh`](../scripts/ci/ci-gate-common.sh),
while event-specific policies remain in the individual scripts. Checkout and
validation steps are not conditional on successful prerequisites.

On the Actions run's **Summary** page, start with **Core CI result** for the
final gate's inputs and skip explanations. Expand **CI prerequisite details**
for lint, security and image-check results. Analyzer results and skip reasons
appear only in the final table, although both gates still validate them. Expand
individual job details for step outcomes. The final table puts failed,
unexpected or unavailable results before successful and expected skips, with
directions to the job logs. Job details open automatically when prior steps
failed; later cleanup failures are not included. **CI validation preview** is a
collapsed selection forecast, not a result. GitHub may display these summaries
in a different order because jobs finish independently.

The change-detection summary suggests using browser Find to search for **Core CI
result** and points to the **Validate CI result** job logs in the jobs list or
graph. This signpost is unavailable when change detection is skipped, including
scheduled runs, or when its summary cannot be written.

The gate tables distinguish unaffected paths, scheduled scope, reporting
eligibility, unsuccessful prerequisites and unexpected skips. They are written
before gate validation, so failures still have context. A skipped job cannot
publish its own summary; explanations appear on the gate summaries, not directly
on GitHub's skipped check badge. Cancelled runs may not reach the gates and
therefore may have no summary. Summary output does not change the gate's
acceptance rules.

Both gates use `!cancelled()`: failed/skipped dependencies still reach their
result checks, but cancellation stops the gates. Periodic security/update jobs
also use this guard to run despite scheduled change detection being skipped.
Every PHP-bootstrap consumer ends with container cleanup using `always()`. In
the PHPUnit job this runs after report processing and all artifact uploads,
including when setup, tests or uploads fail. Cleanup stops the job's Compose
development container, not the separate MariaDB job service.

Both dependency-security checks run after successful bootstrap unless the run is
canceled, even if the earlier check fails. Either failure still fails the
security job and the required CI gates.

Documentation checks also run independently after successful bootstrap unless
the run is cancelled. Markdown lint remains selected by Markdown changes;
metadata and link checks still run when Markdown lint fails. Either check's
failure remains blocking.

Core CI cancels older runs in the same workflow/ref concurrency group. Schedules
have a separate `-schedule` group and cannot cancel ordinary validation on the
same ref. PR edits create runs and can cancel older validation. CodeQL has its own
workflow/ref cancellation group. Docker image, Composer and CVE maintenance use
separate concurrency groups per selected base branch without cancelling an
active run. Scheduled and manual runs share the default-branch group with
`workflow_run` events when they target the default branch. Each group allows up
to 100 pending runs; further arrivals are cancelled when the queue is full.
Events can wait in that queue before their job conditions are evaluated,
including events that later prove ineligible. GitHub processes waiting runs in
order of entry into the concurrency group, not necessarily event creation or
dispatch order. Waiting runs retain their original event and must still pass the
existing source and base checks.

The three maintenance workflows subscribe to completed upstream workflows.
GitHub creates a `workflow_run` entry before the job-level guards check whether
the upstream event, result and branch qualify for fallback or recovery. Most
entries can therefore finish as skipped without performing maintenance. A skipped
entry is not evidence that recovery succeeded, and a failed entry needs
inspection of its jobs and source run. In **Actions**, open the maintenance run
and its triggering upstream run to check their results. Changing the event filters
to hide skipped entries could also exclude eligible recovery events.

Action and recipe maintenance use separate per-branch groups with GitHub's
default single pending slot. A newer pending run replaces the previous pending
run, but does not cancel the active run. For queue limits and ordering, see
[GitHub's concurrency documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).

## Containers and test setup [ᐞ](#table-of-contents)

<a id="containers-and-test-setup"></a>

All jobs pin the Ubuntu runner release rather than using `ubuntu-latest`, so
GitHub's next rollout will not implicitly change the OS. Core CI defines its
runner label once in the `changes` job and reuses it through the `ubuntu_runner`
YAML anchor. Standalone workflows specify their own labels because YAML anchors
are local to each file.

Most PHP/tooling jobs share [`php-bootstrap`](../.github/actions/php-bootstrap/action.yml),
which builds the development Docker target and starts the Compose PHP service
without the application entrypoint. PHP, extensions and coverage tooling come
from the development image, not a separate runner PHP installation.

Bootstrap image builds do not publish Docker's build summary, avoiding repeated
setup details across jobs; inspect the bootstrap step logs for build failures.
Application image builds retain their Docker build summaries.

By default, bootstrap installs Composer dependencies and prints tool versions.
After installation, `make install` ensures that the ignored `config/schema.json`
exists, rebuilding the debug container only if needed. Deferred installs use the
same target. Bootstrap jobs that skip installation do not run this step.
Documentation/workflow checks and image-update checks disable both. Docker PR
maintenance and core image-update checks opt into `build-target: maintenance`, a
minimal PHP target containing Composer and the Bash, Make, jq and Python tools
used by maintenance and offline image tests. It uses the same idle Compose PHP
service without development-only packages, Xdebug or application initialization.
Other bootstrap callers default to `development`; maintenance rejects dependency
installation, Composer caching and version reporting. Maintenance never imports
or exports the development build cache. Tests defer installation and version
output until CI configuration and JWT keys exist. Tests and reporting opt into
Composer download caching despite deferring installation; cache keys include all
Composer lockfiles.

The `install-dependencies`, `cache-dependencies`, and `print-versions` inputs
accept only the exact strings `'true'` and `'false'`. Bootstrap calls
[`ci-validate-bootstrap.sh`](../scripts/ci/ci-validate-bootstrap.sh) to validate
these and the build target before any cache, environment, or container setup.
Malformed or empty boolean values fail explicitly instead of silently disabling
steps; diagnostics name the input without printing its value.

Project Make targets execute in the Compose PHP development container.
Docker/Buildx, registry authentication, GitHub actions and artifact operations
run on the runner host. See the [development guide](DEVELOPMENT.md#continuous-integration)
for cache boundaries and container-routing details.

The PHPUnit job starts a health-checked MariaDB service, copies CI environment
templates, generates JWT keys, installs dependencies and runs
`make run-tests-php`. MariaDB's dynamically assigned host port is forwarded to
the PHP container through `host.docker.internal`; it does not use a developer's
persistent database volume. Do not reproduce this setup by overwriting local
environment files or running `make configure-ci` locally.

## Security and maintenance workflows [ᐞ](#table-of-contents)

<a id="security-and-maintenance-workflows"></a>

**Dependency Review** compares dependency changes for known vulnerabilities. The
action selects PR or merge-group base/head revisions natively. This is the
separately required `dependency-review` context, not a full installed dependency
audit or an image scan.

**CodeQL** analyzes GitHub Actions (`languages: actions`, no build). It does not
analyze PHP. Results go to code scanning; PHP analysis is covered by the core
analyzer jobs and optional SonarCloud reporting.

**Scorecard** assesses repository supply-chain practices, publishes results to
OpenSSF for this public repository, and uploads SARIF to artifacts and code
scanning. It does not run on ordinary PRs and is not required for merging.

### AI conflict resolution [ᐞ](#table-of-contents)

<a id="ai-conflict-resolution"></a>

**Resolve pull request conflicts** runs after **Rebase pull requests** completes.
Automatic runs select one unreported, ready, same-repository conflict targeting
the default branch. Manual runs also select at most one default-branch conflict.
Stacked children remain untouched until they target the default branch.

Manual runs accept an optional `pull_request` number to select a specific PR,
including a draft or an already reported conflict. Without a number, the workflow
selects the lowest-numbered unreported eligible PR. Forks cannot be updated.

Use **Actions > Resolve pull request conflicts > Run workflow**, select
`master`, and run the workflow. The workflow must first exist on `master` for
GitHub to show the manual button. From the repository root on the Docker host:

```bash
gh workflow run resolve-pr-conflicts.yml --ref master
gh run list --workflow resolve-pr-conflicts.yml --branch master --limit 5
```

This is not a dry run. Eligible PR branches can be rewritten.

To select #4175 explicitly, enter `4175` in the manual PR-number field, or run
this command from the repository root on the Docker host:

```bash
gh workflow run resolve-pr-conflicts.yml --ref master -f pull_request=4175
```

The reusable Copilot workflow reads immutable evidence prepared by trusted
default-branch code. It cannot choose a publication target or push branches.

Discovery and preparation retry unknown mergeability up to three requests, with
two-second waits. Discovery can still select another known conflict. If no
eligible conflict is found and mergeability remains unknown, the run fails
explicitly rather than reporting that all PRs are clean.

Every response must match the requested PR number before it is used.

Preparation pins the live base branch tip directly from Git. The PR API's
`base.sha` can be an older snapshot and is not treated as the current base. The
live base is rechecked before publication.

The caller's `resolve` job grants the generated framework `checks: read`,
`issues: write` and `id-token: write` for reporting and authentication.

The workflow token remains read-only for repository contents. Branch writes
still require the separate App or PAT.

A separate job recomputes each resolution and runs Markdown and link checks.
Automatic updates require a provable single unsigned commit modifying at most
five regular `doc/*.md` files. Compatible anchored sections and navigation entries
retain both versions. Divergent existing-section edits remain blocked.

Branch updates use the existing rebase App or PAT, exact head leases, live base
checks and branch-protection checks. The workflow never checks out PR code for
execution, bypasses protection or merges a PR. Updated branches run normal PR CI.

Code conflicts and uncertified histories receive proposals, not automatic fixes.

The AI asks a focused question only for concrete contradictory requirements.
Technical blockers do not request routine approval.

PR comments record exact revisions and link to their run. Automatic runs skip
unchanged reported pairs.

For this personal repository, configure `COPILOT_GITHUB_TOKEN` as a repository
Actions secret using a fine-grained PAT with **Copilot Requests** permission and
an account with Copilot access. Do not grant that token branch-write permission.

Missing inference or branch-update credentials are explicit failures.

Use the GitHub secret editor to configure the token. Alternatively, enter the
token interactively on the Docker host:

```bash
gh secret set COPILOT_GITHUB_TOKEN --repo tarlepp/symfony-flex-backend
```

Maintain the paired agentic source and generated lock, not the lock by hand.
Routine Action maintenance proposes source pin updates and regenerates the lock.
Compiler-owned updates are advisory and require separate review.

Use the pinned compiler from the repository root on the Docker host:

```bash
gh extension install github/gh-aw --pin v1.4.8
gh aw compile --gh-aw-ref v1.4.8
```

Compile all workflows: compiling one workflow skips compiler post-processing and
can change unrelated failure-issue expiry behavior. Commit compiler-generated
action metadata and attributes with the workflow.

The automated updater pins the compiler version, source commit and Linux binary
checksum in `scripts/ci/action-update-pr.sh`. Verify and update all three
together when upgrading the compiler, including the corresponding test fixture.

The CI gate checks source hashes and authored shell commands. Workflow lint also
audits generated YAML, with narrowly scoped exceptions for documented GitHub
fields missing from actionlint v1.7.12.

Local checks do not prove hosted inference or a branch update succeeded.

### Automatic PR rebasing [ᐞ](#table-of-contents)

<a id="automatic-pr-rebasing"></a>

The rebase workflow runs trusted default-branch code on pushes to `master`, after
core CI completes, and hourly. Merging a PR into `master` or pushing directly to
`master` queues reconciliation without waiting for post-update CI. It also
accepts manual runs and `repository_dispatch` events. Runs are serialized, so a
new run may wait for an earlier reconciliation. Later CI completion can trigger
another run; branches already up to date are not rewritten.

Pushes made with `GITHUB_TOKEN` do not trigger the push workflow. The hourly and
manual triggers remain available when GitHub suppresses those follow-up events.

The workflow processes same-repository PRs parent first. It uses recorded base
and head tips to identify the commits belonging to each PR, then pushes with an
exact-SHA `--force-with-lease`. It uses the maintenance App or PAT, so updated
branches trigger normal PR checks. The credential needs Contents and Workflows
write access and must not bypass branch protection. The workflow never executes
PR code with its credentials.

Forks are skipped. Protected branches, signed commits, merge histories, content
conflicts and unverifiable boundaries are reported as needing manual attention.
Blocked parents stop their descendants, but independent chains can still update.
The logs and job summary list each outcome, with clickable PR references in the
summary. A run with blocked PRs can succeed, but its summary explicitly reports
partial completion rather than claiming every PR was updated.

API, authentication, Git execution, concurrent branch changes and publication
errors still fail the workflow. The workflow does not resolve conflicts. Earlier
branches may already have been updated when a later branch is blocked or fails.
Recheck the remaining PRs and resolve them manually. Protection and PR metadata
are checked before each push, but those checks and the push are not atomic.

Trusted branch-tip snapshots are stored in Actions artifacts for up to 90 days,
subject to repository retention limits. Push and manual runs supply snapshots
only if their commits are in the current default-branch history. A tag with the
same name as the default branch cannot supply an unrelated snapshot. A first run
can record snapshots only where the current base is already an ancestor of the
head. If no snapshot is available for a stale PR, the workflow can recover its
boundary from GitHub pull-request workflow-run metadata. The repository, PR,
branch references and exact head must match, every matching record must agree on
one base, and that base must be an ancestor of both the head and current base. If
no matching record exists, or its base is in the current base but not in the PR
head, a single linear PR commit can use its parent as the boundary when that
parent is already in the current base. Signed commits and conflicts remain
blocked. Incomplete records, duplicate run IDs, the 1,000-result search limit,
conflicting records or a historical base outside the current base block the
rebase. An existing snapshot that no longer matches is not replaced by either
fallback. PRs without verified boundaries require manual handling, not a
successful rebase. Malformed or conflicting API evidence remains an operational
failure.

To request a real reconciliation, select **Actions > Rebase pull requests > Run
workflow**, choose the default branch and confirm. A manual run from another
branch fails before authentication. The workflow definition comes from the
selected ref, so only trusted users should dispatch it.

Alternatively, run this from the repository root on the Docker host:

```bash
gh api --method POST repos/tarlepp/symfony-flex-backend/dispatches -f event_type=auto-rebase-pull-requests
```

The caller needs permission to dispatch repository events. Inspect the Actions
run for **Rebase pull requests** and wait for fresh PR checks after any branch
update. This command can rewrite eligible PR branches; it is not a dry run.

**Update GitHub Action pins** runs daily at 06:17 UTC and on manual dispatch. It
uses the existing Action and workflow-tool checker inside the development
container. Action candidates create or refresh a single PR for the selected base;
tool updates remain advisory. The checker includes major versions and moved tags,
which require explicit review of upstream release notes and compatibility before
merging. Discovery, pin and lookup failures fail the workflow without publishing.
The run summary distinguishes findings and PR outcomes; unavailable means no
finding was produced. This workflow does not alter the required core CI gate.

The PR changes discovered workflow and local action SHA pins and version
comments. Agentic updates also include their compiler-generated locks. The job
verifies the pinned compiler checksum, reproduces the unchanged baseline, and
rejects generated changes outside the source pin plan. Compiler-owned findings
remain advisory. If an old pin has more generated occurrences than planned
source changes, the job cannot identify which occurrences are authored and fails
without publishing the batch. Fingerprint verification also fails closed for
sources with imports, inlined imports, or template expressions in the Markdown
body; update those workflows manually. It uses the same App or PAT and
workflow-write permission described below for image maintenance; missing
credentials fail when a PR is needed. The publication step stages only verified
changed files using literal Git pathspecs, so absent workflow extensions do not
cause unmatched-glob failures. The checker resolves candidate tags, but the PR
and normal CI do not prove upstream compatibility. Tool validator metadata and
checksums remain manual updates.

Scheduled checks use `master`, the default branch, after the workflow is merged
there. To update a selected branch manually, choose **Actions > Update GitHub
Action pins > Run workflow**, or use GitHub CLI from the repository root on the
Docker host:

```bash
gh workflow run action-updates.yml --ref master
gh run list --workflow action-updates.yml --branch master --limit 1
```

Replace `master` with the branch to update. Dispatch can create or refresh a PR;
it is not a dry run. Run logs contain the findings; see the [Action update guide](ACTIONS_UPDATE.md#checking-for-updates)
for local checks and the pin-update procedure.

**Update Docker image pins** runs daily at 04:17 and 16:17 UTC, on manual
dispatch, and after core CI completes. Recovery follows any failure on an open,
same-repository bot-generated image-update or PHP-minor PR. It checks workflow
and PR metadata read-only, then refreshes the same PR from trusted default-branch
code without checking out or executing PR code.

Successful push CI on the default branch also provides a fallback when no
successful default-branch image update job has completed in the past 12 hours.
The read-only guard checks paginated workflow and job history; skipped recovery
runs and PHP readiness alone do not suppress maintenance. API errors fail the
guard explicitly. An eligible fallback runs both PHP readiness and normal image
maintenance from the trusted default branch, using the usual per-base PRs. It
shares maintenance concurrency and rechecks history after waiting, so a recent
scheduled, manual or fallback success suppresses redundant work. Failed runs do
not reset the 12-hour window. Scheduled and manual runs remain unrestricted.
This fallback needs successful default-branch push CI; it is not an independent
timer and cannot guarantee execution in an inactive repository.

Scheduled runs target `master`, the default branch, after the workflow is merged
there. They create or update the same maintenance PR when updates are available,
without creating duplicate PRs on each run. It applies stable minor/patch
updates within each image's current major version and refreshes digests,
preserving variants and existing platforms. PHP is patch-only: when the PHP tag
changes, the workflow refreshes PHP requirements, platform settings, and
lockfiles for the root and every tool without upgrading packages. When the PHP
tag is unchanged, it verifies those baselines and lockfiles and fails on drift
for manual review. The workflow synchronizes Doctrine's `server_version` and the
core CI MariaDB service tag and digest with the MariaDB Dockerfile, including
digest-only changes and existing drift. CI's PHP runtime comes from the shared
PHP Dockerfile. It updates existing tagged digest pins in Dockerfile `FROM` and
external `COPY --from` instructions; other Compose and workflow image references
are outside its scope. It verifies the Dockerfile pins before creating or
updating one PR per selected base branch. No changes means no new PR. The Actions
run summary shows the base branch, step and PR outcomes, a changed-file summary
(including lockfiles), and the exact image pin, CI service and Doctrine diffs.
The generated PR starts with the actual changed-file summary and old/new image,
Composer configuration and database configuration lines. Its validation section
reports maintenance step outcomes, explains conditional verification, and
distinguishes both from PR CI; lockfile changes are listed without embedding their
full diffs. Existing core CI gates are unchanged; the updater does not build its
proposed images or run application tests.

The [image-update coverage guide](DOCKER_MULTI_PLATFORM.md#automatic-update-coverage)
distinguishes eligible Dockerfile pins and synchronized settings from the
frontend directive, unpinned Compose images and other references requiring
separate review. A no-change run does not mean those excluded images are current.

For digest-only updates, the PR and Actions run summary share the same report of
runnable platform changes and available base-image and source-revision metadata.
Expand the details to compare the old and new indexes, platform annotations and
non-runnable descriptors such as attestations. Missing or inaccessible indexes
are reported as unavailable. Registry metadata does not explain the publisher's
intent or identify exact package changes, so reviewers must consult upstream
sources when those details matter.

The separate **Check PHP minor upgrade readiness** job uses the same schedule
and manual dispatch. The run summary reports the newest stable patch of the next
PHP minor for the current variant, or that no candidate is available. It
verifies the candidate pin and platform coverage, builds the candidate
development image, and checks PHP and extension requirements from the
application and tool Composer lockfiles against the actual candidate runtime. A
build or platform requirement blocker is advisory; failed lookups and incomplete
checks fail the readiness job without stopping the updater. When the development
build and lockfile checks pass, the job updates the PHP pin, Composer PHP
requirements and platform settings, and refreshes the lockfiles without changing
package versions or references. It then opens or updates a separate PHP
migration PR for the selected base branch. The summary links the PR or explains
why one was not submitted. This PR requires the Docker image update App or PAT;
it never falls back to `GITHUB_TOKEN` because PR CI must run. The job does not
auto-merge or close an existing migration PR when a later readiness check is
blocked. Normal PR CI still runs the application tests and both image builds
before merge.

Confirmed Composer platform blockers and extension compiler errors create a
repository issue for the PHP minor and image variant, scoped to the selected base
branch. New issues include the readable result, specific compiler or Composer
reason, and a link to the full run diagnostics. Subsequent runs reuse open issues
across patch releases; transient registry failures and unclassified build failures
do not create issues. Once readiness passes, the PHP migration PR links matching
open issues with closing keywords. GitHub closes them when the PR reaches the
default branch, not when a stacked PR is merged into a different branch. Issue
lookup or creation failures fail the readiness job; the separate routine image
updater still runs. The readiness job uses `GITHUB_TOKEN` with repository Issues
write permission, while the migration PR still uses the configured App or PAT.

The image-update job waits for readiness evidence, but still runs after a failed
or skipped readiness job unless the workflow is cancelled. The readiness job
summary and image-update PR show the same current image, candidate, result, reason
and diagnostic structure. The update overview points to the readiness summary,
or explicitly reports when its publication was unavailable. Actions highlights
blockers with a warning. Both reports keep full errors collapsed by default. A
bold build-error explanation remains visible in both reports and identifies the
failing extension when its compiler source path is available. The check writes
evidence to a shared temporary file using a command-local summary override, not
a workflow override of GitHub's reserved per-step summary variable. Compiler
errors, including extension source paths, are preferred over Docker's generic
final build error. Composer blockers name the project and reported package
constraint. Missing reports and failed checks are explicitly unavailable or
incomplete, not compatibility conclusions. This reporting covers PHP minor
readiness only; it does not infer compatibility blockers for other images or
change the patch-only PHP policy of the routine update PR.

Compiler error source paths identify failing PECL and bundled PHP extensions.
The visible extension table shows each observed failure's first error; expanding
the evidence reveals all captured error lines without per-line truncation.
Extensions mentioned only in the install command are not marked as failing.
Since installation can stop at the first failure, missing errors do not establish
compatibility for the remaining extensions.

Major-version reporting belongs to core CI's existing **Check Docker image
versions** job, not this automatic updater. Its read-only
`check-updates --advisory` command reports current-to-candidate versions,
verified pins and platforms, or explicit current/skipped/failed results in the
core CI run summary. Major upgrades require manual review and are never applied
by `update-pins` or included in its automatic PR. A no-change PR result
therefore does not mean there are no newer major versions. Reporting runs daily
at 00:23 UTC and on manually dispatched core CI runs (which also run the other
core checks). Confirmed updates are advisory; lookup and pin-validation errors
still fail core CI, but cannot block the independently running updater. No
required-check context is added, and the updater does not repeat the broad
version lookup.

The workflow must exist on `master` before GitHub enables manual dispatch, even
when selecting another branch. In **Actions > Update Docker image pins > Run
workflow**, choose the branch that should receive the update PR. For a stacked
demonstration, choose the implementation branch, not its parent, so the run
includes the new helper and workflow.

Image-update PRs require a GitHub App or PAT. Use a GitHub App installed on this
repository with **Contents: Read and write**, **Pull requests: Read and write**,
and **Workflows: Read and write**. Configure its client ID as the
`DOCKER_IMAGE_UPDATE_APP_CLIENT_ID` repository variable and its private key as the
`DOCKER_IMAGE_UPDATE_APP_PRIVATE_KEY` repository secret.

The workflow mints a short-lived token scoped to this repository. The routine
updater requests all three permissions because its PR can change the CI workflow;
the PHP minor updater requests only Contents and Pull requests. The token action
revokes it during job cleanup.

Authentication precedence is App, then `DOCKER_IMAGE_UPDATE_TOKEN` (a
fine-grained PAT with the same permissions). Update existing App or PAT permissions
before enabling workflow-file synchronization. Generated PRs trigger CI
automatically with the App or PAT. A partial App configuration fails explicitly,
even if a PAT exists. Failed App authentication does not silently fall back.

From a Docker host checkout with GitHub CLI installed and authenticated, set the
App configuration interactively; the private-key file stays outside Git:

```bash
cd /path/to/symfony-flex-backend
gh variable set DOCKER_IMAGE_UPDATE_APP_CLIENT_ID
gh secret set DOCKER_IMAGE_UPDATE_APP_PRIVATE_KEY < /path/to/app-private-key.pem
```

For the PAT alternative, omit both App settings and enter the token at the
GitHub CLI prompt on the Docker host:

```bash
cd /path/to/symfony-flex-backend
gh secret set DOCKER_IMAGE_UPDATE_TOKEN
```

The default `GITHUB_TOKEN` cannot push workflow-file changes and does not trigger
PR workflows, so it is never used for maintenance PRs. Missing credentials fail
the image-update job before container bootstrap, with setup instructions in the
logs and run summary. Enabling PR creation in repository Actions settings does
not grant workflow-write permission. Existing optional Docker Hub credentials
are supported, and login runs before bootstrap pulls. Token or registry errors
fail the workflow, not an empty success. `make lint-workflows` includes offline
maintenance contracts for authentication, schedule, bootstrap guards, PR
branch/base selection and no-change summaries; these do not execute the GitHub App
or PR actions.

From a Docker host checkout of this repository, with GitHub CLI installed and
authenticated, dispatch after the workflow is available on `master`. Set
`BASE_BRANCH` to the branch containing the implementation to demonstrate a
stacked run, or leave `master` for ordinary maintenance:

```bash
cd /path/to/symfony-flex-backend
BASE_BRANCH=master
gh workflow run docker-image-updates.yml --ref "$BASE_BRANCH"
gh run list --workflow docker-image-updates.yml --branch "$BASE_BRANCH" --limit 1
```

Inspect the matching run's summary for the PR URL or the explicit no-change
result. A successful static lint or a different green CI run does not prove PR
creation. If all pins are current, wait for an upstream update rather than
deliberately downgrading application images to manufacture a PR.

**Vulnerability Scan** builds both Docker targets independently of core CI. The
graph below shows the steps for each matrix target:

```mermaid
flowchart LR
    Trigger["Daily / manual"] --> Build["Build and load image"]
    Build --> Sarif["Generate Trivy SARIF (exit 0)"]
    Sarif --> Upload["Upload existing SARIF unless cancelled"]
    Upload --> Enforce["Trivy enforcement (exit 1 on findings)"]
```

Both this workflow and core image builds enforce fixable `CRITICAL,HIGH`
OS/library vulnerabilities with Trivy; unfixed findings are ignored. The
separate SARIF generation step does not enforce the threshold: the later scan
does. Image-scan reports can therefore be available even when enforcement fails.
Scan failures may also be operational errors; inspect the scan logs. Successful
SARIF generation alone does not establish upload success or absence of findings.
After a successful build, the blocking scan also runs if SARIF generation or
upload fails, unless the run is cancelled. Report and upload failures still fail
the job; a failed or skipped build prevents the scan. The scheduled/manual SARIF
report includes all severities by default, while the blocking scan and core PR
SARIF report use only `CRITICAL,HIGH`. Both reports ignore unfixed findings.

Neither workflow pushes images to a registry (`push: false`). Core CI exports
image archives for the separate scan jobs; scheduled/manual vulnerability scans
load images into the runner's Docker daemon. Each core scan starts after its own
build succeeds, even if the sibling build fails. A failed or skipped build does
not start its scan. Each scan downloads its own target archive without
rebuilding; a missing archive after a successful build fails the scan. Failed
builds and scans still fail the final merge gate. Successful change detection
must explicitly select Docker validation. Core PR SARIF generation still
requires a downloaded image and a same-repository PR; fork PRs run the blocking
scan without SARIF uploads. Core builds read target-specific GitHub Actions
caches and write them only on `master` pushes. Scheduled vulnerability scans
disable build cache; manual scans may read core image caches. Builds pull base
images and bypass the production stage cache. Bootstrap similarly disables cache
on schedules and writes its own cache only on `master` pushes.

Docker **update availability** in core CI is advisory: newer stable images
produce warnings and a maintenance summary, not a failing gate. On `master`
pushes and schedules, optional Docker Hub login runs before bootstrap so its
image pulls also use the supplied credentials. PRs and other events remain
anonymous; logout runs even after a failure. Both image-update workflows use
`scripts/ci/ci-docker-hub-auth.sh` on the runner; changes to this helper select
image checks, workflow validation and tooling checks. Registry/checker errors,
invalid pins and helper regression failures still fail. Pin verification and
vulnerability enforcement remain blocking. See [Docker image maintenance](DOCKER_MULTI_PLATFORM.md)
for update procedures.

### Overlapping dependency updates [ᐞ](#table-of-contents)

<a id="overlapping-dependency-updates"></a>

The weekly [Dependabot configuration](../.github/dependabot.yml) and the custom
maintenance workflows can propose updates to the same dependencies. Both remain
configured in the repository; their PRs can overlap and run separate CI. They do
not have identical coverage:

* **GitHub Actions:** Dependabot groups updates for configured workflows. The
  custom workflow proposes Action SHA pin updates, including major versions and
  moved tags; workflow-tool updates are advisory. It uses the repository's
  Action update checker and PR preparation scripts to resolve candidates and
  update pins.
* **Composer:** Dependabot groups root production dependencies and each
  configured tool project. The custom workflow proposes compatible non-major
  application and tool updates and tracks major candidates in an issue. Its
  repository maintenance scripts discover, resolve and validate the changes
  before preparing the PR.
* **Docker:** Dependabot groups production image updates in the configured
  directories. The custom workflow updates supported Dockerfile pins within the
  current major, with PHP patch-only, and separately checks PHP minor readiness.
  The repository's `scripts/docker/docker-images.sh` resolves multi-platform
  index digests, preserves existing runnable platforms, and verifies that the
  resulting pins match their tags. Separate scripts synchronize the CI MariaDB
  image and Doctrine version. See the [image update coverage and commands](DOCKER_MULTI_PLATFORM.md#automatic-update-coverage)
  for supported references and manual verification.

When proposals overlap, compare their target branches, dependency versions and
changed files before choosing which PR to review. A grouped PR may contain
additional changes that another proposal does not cover. Review release notes,
compatibility, security implications and required CI for the selected changes;
do not assume that one passing PR validates another. In particular, check image
tag and digest parity and multi-platform coverage for either source; the custom
workflow's checks do not automatically validate a separate Dependabot PR. After
merging, check remaining proposals against the updated base and close or refresh
redundant PRs only after confirming that no distinct updates would be lost.

Dependabot security alerts and security-update PRs depend on repository settings
and ecosystem support. They are separate from scheduled version-update PRs and
from the bounded [CVE remediation workflow](#manual-cve-remediation). Check the
repository's security settings and alerts rather than assuming either mechanism
covers every vulnerability.

### CVE remediation [ᐞ](#table-of-contents)

<a id="manual-cve-remediation"></a>

Failed security-check steps in scheduled or manually run default-branch **CI**
and failed blocking Trivy scan steps in **Vulnerability Scan** automatically
trigger fresh discovery. Other failures, including image builds and SARIF uploads,
do not. The workflow verifies the same-repository source, exact default-branch
commit and run attempt before checking the job steps. A stale run or failed
lookup blocks detection; the failed scan may itself be an infrastructure error.
Fresh discovery, not the triggering failure, determines whether a fix is needed.

After this workflow reaches `master`, open **Actions > Prepare CVE fix pull
request > Run workflow**. Select the affected branch and paste a completed core
CI or Vulnerability Scan run URL or ID into **source-run**. The run must belong
to this repository, match that branch's current commit, and originate from a
push, schedule or manual event. PR merge runs, forks, stale evidence and other
workflows fail explicitly; run CI manually on the selected branch first when
needed. Dispatch performs real builds and may publish a PR, not a dry run.

The workflow requires the same App or PAT settings described above for image
maintenance; its App token requests only Contents and Pull requests write
permissions. Missing credentials fail before bootstrap. From a Docker host
checkout with authenticated GitHub CLI, the UI-equivalent invocation is:

```bash
cd /path/to/symfony-flex-backend
gh workflow run cve-remediation.yml --ref master -f source-run=RUN_ID
```

Replace `RUN_ID` with the selected run ID and `master` with its branch. Fresh
Composer audits cover the application and all `tools/*` lockfiles. Vulnerable
packages and necessary dependencies may move only to stable patches within their
installed major/minor; exact direct pins may advance to those patches. Other
constraints are preserved. Plugins, recipes and scripts are disabled to avoid
unrelated generated changes and tool forwarding. Tool fixes are committed
separately before application updates.

Both PHP targets, including Composer updates, are rebuilt without cache and
scanned with current Trivy data using the existing fixable HIGH/CRITICAL OS and
library scope. Trivy stores its database cache in the runner's temporary directory,
outside the checkout, so cache files do not interfere with the package-only
publication guard. Debian findings generate targeted upgrade blocks before each
affected target's entrypoint, after source copies, with minimum-version checks.
Only affected installed packages and required apt dependencies are upgraded,
using configured repositories. For findings in the pinned global pnpm's own
development-image installation, the workflow selects the newest stable pnpm
release within the pinned major. Other Node package locations remain unsupported.
No CVEs or fixed versions are hard-coded into the workflow.

After preparing changes, the workflow rebuilds both proposed images without
cache and blocks publication if either Trivy scan reports a fixable HIGH or
CRITICAL OS or library finding. Registry failures, no newer same-major pnpm
release, and unsuccessful candidate builds or scans block publication.

Unsupported ecosystem findings, missing evidence and solver failures block PRs.
Composer dependency additions/removals, broader Composer releases and base-branch
changes also block publication. This is deliberately not a universal automated
fixer. A clean fresh discovery can produce no diff and therefore no PR, even if
the historical run failed. A clean uncached rebuild does not repair cached CI
images; rerun the original scanner with its cache bypassed before declaring that
finding resolved.

When core CI fails on an open, same-repository bot-generated CVE PR targeting the
default branch, the workflow performs fresh Composer audits, uncached image
builds and vulnerability scans from trusted default-branch code, then updates
that same PR. The failed CI run is recorded as the recovery trigger, not as
vulnerability evidence. PR code and historical scan results are not checked out
or used for the new remediation. Recovery still publishes only bounded,
package-only findings.

Reports and diagnostics remain in step logs and the seven-day
`cve-remediation-evidence` artifact once the development container starts;
inspect them when a run is blocked. If detection or bootstrap fails, check those
job logs because the artifact may not exist. Workflow summaries link a confirmed
PR when available and identify the remaining review and CI steps.

Composer execution, tool commits, package-only/base guards and summary rendering
run through the [phase helper](../scripts/ci/package-maintenance.sh). Named steps
and their environments/conditions remain in YAML; validation and publication
policy are unchanged.

Maintenance fixes use regular Composer manifests/lockfiles and the regular
Dockerfile only. Symlinked package files, tool directories or Dockerfiles block
automation rather than redirecting writes. Composer uses `COMPOSER=composer.json`
regardless of inherited overrides; updates disable installation, scripts and
plugins. Unsupported fixes never fall back to rewriting executable scripts or
validator pins; they require a separately reviewed change.

Before publication, the shared guard checks committed changes from the source
SHA, staged changes, unstaged changes and non-ignored untracked files separately.
Renames are inspected as removal/addition pairs so neither path is hidden. Only
root and one-level `tools/*/` Composer manifests/lockfiles are allowed; CVE
maintenance additionally permits the Dockerfile. Removed or symlinked inputs,
executable scripts, validator metadata and all other paths block publication.
Ignored build reports and installed dependencies are not candidates. Git
inventory failures and a moved base also block publication; the PR action's path
allowlist is a second boundary, not a substitute for this check.

Generated PRs contain only affected manifests, lockfiles and Dockerfile package
updates, never documentation. They preserve the PR template and distinguish
fresh discovery and pre-publication scans from final-commit validation. Normal
PR CI validates the final images, packages and application. Core security CI
audits application and tool lockfiles, including tools not installed in
production. Neither successful preparation nor opening the PR proves that the
original CVEs are fixed; require the matching final-commit checks before merging.
Existing vulnerability thresholds and required gates remain unchanged.

### Composer package updates [ᐞ](#table-of-contents)

<a id="composer-package-updates"></a>

After this workflow reaches `master`, open **Actions**, select **Update Composer
packages**, then **Run workflow** and choose the base branch. It runs daily at
05:43 and 17:43 UTC on the default branch. Dispatch can publish a package-only
PR and create or refresh an issue; it is not a dry run. From a Docker host
checkout with authenticated GitHub CLI, the UI-equivalent invocation is:

```bash
cd /path/to/symfony-flex-backend
gh workflow run composer-updates.yml --ref master
```

Discovery runs Composer `outdated` directly against the root and every
`tools/*/composer.json` lockfile. The latest inventory includes transitive
packages and ignores platform requirements for major-upgrade tracking; minor and
patch inventories use Composer's matching update filters without ignoring
platform requirements. Scripts and plugins are disabled, and discovery does not
install dependencies or boot the application. Stable minor/patch releases may
update existing packages within their installed major; exact direct pins may
advance to those releases. Existing non-exact requirements, PHP/extensions and
the configured Symfony release line stay unchanged. Symfony components following
that line receive patches only; independently versioned Symfony packages follow
their own major. Necessary stable dependency additions/removals are allowed.
Development branch dependencies may refresh references without changing their
declared version. Unavailable compatible solutions, discovery failures,
unexpected major changes, prereleases, downgrades and base-branch movement block
PR publication.

The shared phase runner also handles Composer shell phases. It runs project
commands inside the already-started CI PHP container. Named steps, credentials,
publication and cleanup remain in YAML.

The same full-layer publication guard described above applies here, but without
the Dockerfile allowance. Separate tool commits do not bypass it, and reverting
a staged edit only in the working tree cannot hide a disallowed path.

Resolving respects the existing Composer platform configuration and development
container extensions; it never ignores platform requirements. Scripts and
plugins are explicitly disabled to avoid broad hooks, tool forwarding and Flex
recipe/configuration changes. Each project must pass Composer validation and a
locked security audit. Composer always uses `COMPOSER=composer.json`, ignoring
inherited alternate-manifest overrides. Symlinked manifests, lockfiles and tool
directories block automation before Composer runs; update resolution uses
`--no-install` and never rewrites executable source files.

Tool changes are committed separately before application updates; unchanged tools
produce no empty commit. The branch checkout is checked against the triggering
commit before discovery, so the PR action can retain the tool commit without
silently updating from a newer base. Final application tests, static analysis and
image scans run in normal PR CI. Preparation does not prove that the updated
application works. If core CI fails on an open, same-repository bot-generated
Composer update PR, the workflow reruns the package discovery from trusted
default-branch code and refreshes that PR without executing its contents.

The workflow requires the same App or PAT settings described above for image
maintenance; the App token requests Contents and Pull requests write, not
Workflows. Missing PR credentials fail before bootstrap. The workflow token has
separate Issues write permission for tracking only, never for PR creation. The
PR branch is stable per base branch, so reruns refresh one open update PR. Its
template-based body groups package changes by application or tool project,
distinguishes direct and transitive dependencies, and notes metadata-only changes
and pending CI. Only application/tool Composer manifests and lockfiles are
included, never documentation or recipes. No package names or versions are
hard-coded into the updater or this policy.

One consolidated, marker-identified **Track Composer major upgrades** issue is
maintained per base branch. It lists stable major candidates across application
and tool lockfiles, including transitive dependencies. Discovery ignores platform
limits only for this future-work inventory: tracked releases may require a newer
runtime or other migration work and are never installed automatically. The issue
is refreshed before resolving updates, so solver failures do not hide known
major work. Automation owns its body; keep human review notes in comments. The
issue includes candidate checkboxes and review steps. The job summary shows the
actual preparation and publication outcomes and links to a returned PR; follow
its next steps and check the report artifact when available.

No candidates and no matching open issue means no issue is created. Existing
open issues are refreshed, including a no-outstanding-candidates message; they
are not automatically closed. A manually closed issue is not reopened, but a
later run can create a new issue if candidates remain. Duplicate matching open
issues and GitHub API errors fail explicitly. Step logs and the seven-day
`composer-update-reports` artifact retain discovery, changes and issue evidence.
No compatible updates means no update PR, even if a major-tracking issue exists.

### Symfony recipe updates [ᐞ](#table-of-contents)

<a id="symfony-recipe-updates"></a>

The **Update Symfony recipes** workflow runs daily at 06:13 UTC or can be
dispatched on a selected branch. Dispatch is not a dry run: it can create or
refresh one combined recipe PR using the same App or PAT credentials described
above. It does not update Composer packages. From an authenticated Docker host:

```bash
cd /path/to/symfony-flex-backend
gh workflow run symfony-recipe-updates.yml --ref master
```

The workflow installs locked packages without plugins or scripts, then runs Flex
in the PHP development container. For each installed outdated recipe it compares
the old and new recipe inputs, checks the affected paths and applies the update.
Each recipe is attempted in a disposable runner-only clone. Successful updates
are incorporated into one branch-scoped PR; the PR body identifies the old and
new recipe references. Missing recipes for installed packages are also proposed
in isolated attempts. Installation supports file-copy recipes without
overwriting existing files, and blocks other configurators for manual review.
Flex's forced install runs only in the disposable checkout after these guards,
with scripts disabled. Failed or unexpected changes are never published.
Installation proposals require configuration and security review before merging;
recipe defaults can change intentional application settings.

Only runs on the repository default branch create, refresh or close issues.

Runs on other branches still prepare recipe PRs and reports, but do not create
duplicate tracking issues or close issues based on unmerged resolutions.

Confirmed Flex conflicts create or refresh one open issue per recipe on the
default branch using the workflow token's `issues: write` permission. Conflicted
changes are excluded from the PR, while clean updates continue. Issues and any
combined PR identify the unmerged paths observed by the runner; if none are
reported, inspect the workflow run. Before attempting updates, the workflow checks
open automation issues against the clean default branch. It closes an issue as
completed when the installed recipe reference matches upstream, or as not planned
when the package or its installed recipe has been removed. Only matching
automation markers for the default branch are eligible. Failed or uncertain checks
retain the issue and fail the closure step. Other issues can still be checked.
This allows obsolete issues to close even when another recipe later blocks
preparation. A clean update proposed in a PR does not close the issue before it
reaches the base branch. Closed issues are not reopened. Other failures, including
missing baselines, copied package files, skipped or absent files, ignored affected
paths, unexpected changes and paths outside the allowed application directories,
stop the run before publication.

Missing-recipe installation issues remain open while the package still needs a
recipe. They close when the installation reaches the default branch and is
current, or when the package is removed.

Workflow and AI guidance changes require manual review. Other Flex warnings are
also blockers. Forced installation is limited to guarded missing-recipe attempts
in disposable checkouts, as described above. Issues are published only after
preparation and the publication guard succeed; a later blocker means earlier
conflicts remain in the run log and are not reported as issues. The selected
base must remain unchanged until publication.

CI on the resulting PR and human review of upstream changes, security settings
and local customizations remain essential; a successful update is not proof of
application correctness. The job summary highlights observed conflict paths when
preparation completes, distinguishes issue publication from unavailable results,
and links to a returned PR. If issue publication fails, consult the run and
rerun after fixing the blocker.

The seven-day `symfony-recipe-update-report` artifact records successful
preparation; failed runs retain diagnostics in their logs. This workflow does
not automatically recover failed PR CI. Rerun it manually after investigating
the failure. A run with no clean updates does not create an update PR.

## Reports and artifacts [ᐞ](#table-of-contents)

<a id="reports-and-artifacts"></a>

| Producer | Artifact/result | Retention |
| --- | --- | --- |
| Lightweight analyzers | `phploc.json` | 14 days |
| Psalm matrix job | `psalm.json` | 14 days |
| PHPUnit | `clover.xml`, `junit.xml` | 14 days |
| PHPUnit | `CodeCoverage`, `PhpMetrics` HTML reports | 14 days |
| Scorecard | `SARIF file` artifact | 5 days |
| CodeQL, Scorecard, image scan | Code scanning results | GitHub-managed |

Test reports originate in `build/logs/`, `build/report/` and
`build/phpmetrics/`. The container-side [`ci-test-reports.py`](../scripts/ci/ci-test-reports.py)
helper validates JUnit before PhpMetrics, checks required files and XML
contents, and prints the test/coverage summary in three separate steps. The
runner appends the summary's stdout to its own `GITHUB_STEP_SUMMARY`; Python
does not run on the runner. On non-scheduled CI runs, the informational
statistics job first publishes selected PHP, Symfony, Composer and PHPUnit
versions from `make tool-versions`, then the outputs of `make project-stats`,
`make check-licenses` and `make docker-builder-platforms`. These describe the
checked-out files, installed dependencies and the GitHub runner's current
builder respectively; the builder platforms do not prove that application images
were built for them. For pull requests, a separate summary compares the merge
base and PR head by project area, excluding the same lockfiles and recognized
generated artifacts. Renames are counted as additions and deletions; binary
files have no line counts. Collection failures are shown in the job overview and
do not block or delay the merge gate. Successful statistics output is collapsed;
failed commands expand with their incomplete output and exit status visible. The
workflow run itself can remain in progress while statistics finish; the
statistics job's 15-minute timeout is unchanged. Setup failures can leave some
summaries unavailable. When PHP analyzers are selected, the lightweight analyzer
job also publishes its existing PHPLoc output and the PHP Insights matrix job
publishes its four score lines. When tests produce usable JUnit results, the test
job also publishes its existing PhpMetrics output. PHPLoc and PhpMetrics output
is collapsed on producer success and expanded with an incomplete-output warning
on producer failure; test totals and coverage remain visible. Summary
publication does not change analyzer or test results; these job summaries may
appear in any order because jobs run in parallel. Changes to
`ci-test-reports.py` select workflow regressions and full PHP/test validation;
changes to `ci-statistics-summary.sh` select workflow validation. After PHPUnit
succeeds or fails (unless cancelled), CI checks required report files and
attempts artifact uploads. Missing required reports fail the job, as do
malformed or structurally invalid JUnit/Clover XML and missing or invalid
nonnegative count metrics. JUnit suite counts must be integers; Clover project
metrics must include statement and covered-statement counts, with coverage no
greater than the total. Zero counts and reports recording failed tests remain
valid inputs. HTML reports are checked only for nonempty files. The
test/coverage job summary is informational and may fail without failing the job;
it does not replace the required artifacts. PhpMetrics needs a usable JUnit
report.

`External reporting` runs on PRs and `master` pushes after both tests and
`ci-summary` succeed. Before checkout, the job checks whether either optional
upload token is available. If neither is available (including fork PRs), it
writes an explicit skip explanation to the job summary and succeeds without
checkout, artifact downloads, PHP bootstrap or container cleanup. Otherwise, it
downloads Clover/JUnit artifacts and starts the PHP container. Coveralls
installation and upload require its token; SonarCloud preparation and upload
require its token. The job overview shows each token's availability and the
separate step outcomes, without exposing token values. A failed Coveralls
installation or upload does not suppress SonarCloud: preparation explicitly
requires successful checkout, both artifact downloads and bootstrap, and
scanning requires successful preparation. Both Sonar steps stop on cancellation.
Coveralls upload still requires successful installation. Each reporter error
remains blocking; independent attempts do not make the job or merge gate green.
Cleanup runs even after failure or cancellation when bootstrap was attempted.
Test-unaffected changes skip the job because tests and artifacts skip; schedules,
manual runs and merge groups also skip reporting.

The job installs and runs the isolated Coveralls tool in the Compose PHP
development container, forwarding its tokens and required GitHub CI metadata.
SonarCloud uses host-side report copies with relative source paths. Upload,
setup and artifact-download errors fail the reporting job and workflow; eligible
reporting must succeed for `Validate CI result` to pass even when tokens are
absent. No reports are uploaded to CodeClimate by the active workflow.

## Reproducing checks locally [ᐞ](#table-of-contents)

<a id="reproducing-checks-locally"></a>

From the repository root on the **Docker host**, start the development
environment if it is stopped:

```bash
make daemon
```

Then run the relevant checks from the same directory. These host-safe Make
targets forward tooling into the PHP container; select only the commands
covering your change:

```bash
make lint-markdown
make check-skills
make lint-workflows
```

For locally reproducible checks selected from the committed PR range, run:

```bash
make pre-pr-checks
```

This host-only target uses the CI selector for `BASE_SHA...HEAD_SHA` (defaults:
`HEAD^` and `HEAD`); uncommitted changes are excluded. Empty or uncertain
comparisons select all local checks. To always run every locally reproducible
check, use:

```bash
make pre-pr-checks-all
```

The all-checks target always builds both application image targets; selected
mode builds them when the Docker category is selected. Either target can
overwrite generated test/report files. Image builds overwrite the local
`symfony-flex-backend:pre-pr-development` and
`symfony-flex-backend:pre-pr-production` tags and require Docker Buildx and
registry access.

Neither target reproduces GitHub-hosted checks such as Dependency Review, the
Symfony Security Checker action, Gitleaks, or Trivy scans/SARIF uploads. Optional
external reporting, scheduled and informational jobs are excluded. These targets
are not a substitute for checking the actual required PR contexts.

For an application failure, run the matching tool instead:

```bash
make phpstan
make psalm
make run-tests-php
```

These are real checks, not a simulation of GitHub scheduling, permissions or
required contexts. `make lint-workflows` includes offline gate regressions but
does not execute hosted jobs. See [validation selection](TESTING.md#selecting-validation)
for narrower tests and [branch protection](REQUIRED_CHECKS.md) for settings verification.
Never set CI environment flags locally to bypass setup guards.

For summary changes, run the workflow validator and output-contract suite from
the repository root on the Docker host with the PHP development service running:

```bash
make lint-workflows
make test-command-output
```

The offline fixtures exercise gate decisions, overview formatting, summary
publication and unavailable results. They do not render GitHub's UI or execute
scheduled jobs, uploads, scans or external services. Inspect the corresponding
hosted run and job logs after an authorized push or dispatch to verify those
surfaces; a skipped or cancelled job may not publish a summary.

## Troubleshooting [ᐞ](#table-of-contents)

<a id="troubleshooting"></a>

| Symptom | First place to look |
| --- | --- |
| Aggregate gate fails | Failed upstream job and gate result log |
| Tests/builds skipped | Event type, change detection and cancellation |
| Required context stays pending | Branch protection's exact check name |
| Image update job fails despite advisory mode | Lookup/pin/helper errors |
| No coverage upload on a PR | Prerequisite results, docs-only diff, tokens |
| Missing Coveralls/SonarCloud update | Reporting logs and optional tokens |
| Trivy report exists but job is red | Enforcement scan after SARIF upload |
| CodeQL default-setup conflict | Choose default setup or YAML, not both |

For an unexpected skip, open `Detect changed files` and inspect the
`CI validation preview` in its log or summary. On schedules the detection job
itself is intentionally skipped. PR edits trigger fresh checks, but retitling a
PR does not fix a validation failure.

To retry a transient failure, open the run under **Actions** and use **Re-run
failed jobs**. If the failure is reproducible, fix its cause and push the
change; do not make a required job optional just to turn CI green. For stale
required contexts, follow [Changing required checks](REQUIRED_CHECKS.md#changing-required-checks).
Merge-queue trigger support does not mean the queue is enabled or live-tested;
see the [merge queue checklist](REQUIRED_CHECKS.md#merge-queue).

## Maintaining this guide [ᐞ](#table-of-contents)

<a id="maintaining-this-guide"></a>

When changing workflow triggers, conditions, `needs`, matrices or artifacts,
update the matching tables and graphs here. Update [REQUIRED_CHECKS.md](REQUIRED_CHECKS.md)
only when merge-policy guidance changes. Keep action pin updates in the
[Actions update guide](ACTIONS_UPDATE.md).

This guide describes checked-in configuration, not evidence that every hosted
event, secret-dependent upload or GitHub setting has been exercised. Local
lint/link checks do not render Mermaid diagrams or prove hosted execution;
inspect the rendered graphs on GitHub when reviewing documentation.

---

[Back to previous](README.md)
