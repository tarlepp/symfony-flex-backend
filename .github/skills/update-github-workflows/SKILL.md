---
name: update-github-workflows
description: Add or change GitHub Actions workflows, CI jobs, triggers, matrices, and shared PHP bootstrap behavior while preserving this repository's prerequisite gates, test setup, and reporting safeguards.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when changing CI behavior in `.github/workflows/` or shared steps
in `.github/actions/`. For action-version and SHA-pin updates alone, use
[update-github-actions](../update-github-actions/SKILL.md). For Docker image changes,
also follow [update-docker-images](../update-docker-images/SKILL.md).

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Repository workflow map](#repository-workflow-map)
    * [Workflow](#workflow)
    * [Validation](#validation)

## Repository workflow map [ᐞ](#table-of-contents)

<a id="repository-workflow-map"></a>

Read the current files before editing; this map is an orientation, not a
replacement for their actual event filters and conditions:

* `.github/workflows/main.yml`: configuration/documentation lint, dependency and
  secret checks, Docker pin verification, static-analysis matrix, tests, and
  development/production image builds with vulnerability scanning. It handles
  pushes to `master`, PRs targeting any branch, merge groups, a schedule, and
  manual runs. Scheduled runs execute the periodic `security-check` and
  `docker-image-check-updates` jobs and both aggregate gates; other jobs are
  skipped. Non-scheduled runs also collect informational project statistics.
* `.github/workflows/dependency-review.yml`: dependency review on PRs and
  `merge_group: checks_requested`, using the action's native base/head SHA
  selection while preserving the required `dependency-review` context.
* `.github/workflows/scorecard.yml`: supply-chain analysis, artifact and SARIF
  uploads, with push, schedule, branch-protection, and manual triggers.
* `.github/workflows/vulnerability-scan.yml`: scheduled/manual development and
  production image builds and vulnerability scans; it does not run on ordinary
  PRs.
* `.github/workflows/codeql.yml`: CodeQL analysis of the workflow files (CodeQL
  does not support PHP).
* `.github/workflows/auto-rebase.yml`: trusted default-branch PR reconciliation
  on pushes to `master`, after CI, hourly, manually and through repository
  dispatch. It uses artifact snapshots, verified workflow-run metadata or a
  provable single-commit boundary, exact-SHA leases and parent-first ordering.
  Preserve fail-closed handling for unverified histories, protected branches,
  conflicts and concurrent changes. Blocked PRs need manual attention without
  failing independent chains; operational errors still fail the run. Keep linked
  summary outcomes explicit.

  See [operator guide](../../../doc/GITHUB_WORKFLOWS.md#automatic-pr-rebasing).
* `.github/workflows/resolve-pr-conflicts.yml`: selects at most one conflict
  targeting the default branch on manual dispatch or after rebase completion.
  Manual runs accept an optional PR number; stacked children stay untouched.

  It calls the paired `ai-conflict-proposals.md` and generated `.lock.yml`.
  Preserve fresh PR checks, fork exclusions and explicit blockers. Pin the live
  base branch tip rather than the PR API's potentially stale snapshot.

  The separate publication job accepts only independently certified documentation
  resolutions, validated against trusted tooling with exact revisions and branch
  protection. Code or ambiguous logic remains proposal-only; never enable
  automatic merges.

  Regenerate with the pinned `gh aw` compiler. Do not hand-edit generated YAML.
  Keep action metadata, source hashes and authored shell checks consistent.
  Generated framework steps still receive syntax, shell and security validation.

  Match the caller's permission ceiling to every generated job, including
  framework activation and conclusion jobs. Keep the grant minimal and scoped to
  the reusable call.

  Routine Action maintenance updates authored pins and regenerates paired locks
  with the pinned compiler. Compiler-owned updates remain advisory; shared or
  expanded old pins block publication when their generated ownership is unclear.

  See [operator guide](../../../doc/GITHUB_WORKFLOWS.md#ai-conflict-resolution).
* `.github/workflows/docker-image-updates.yml`: twice-daily/manual same-major
  image version and digest updates, pin verification, maintenance PR creation
  against the selected branch, a successful default-branch push CI fallback
  after 12 hours without a successful image update job, and trusted refresh when
  core CI fails on one of its generated image-update or PHP-minor PRs.
* `.github/workflows/cve-remediation.yml`: manual same-commit evidence validation
  and automatic detection of failed scheduled/manual default-branch security
  steps, followed by fresh Composer/image discovery and bounded package-only
  PRs. Both proposed images must pass fresh scans before publication. Trivy
  caches outside the checkout so its files cannot block the package-only guard.
  It also rediscovers findings when core CI fails on its own generated PR. Keep
  supported scopes and blockers aligned with the operator guide.
* `.github/workflows/action-updates.yml`: daily/manual Action and workflow-tool
  discovery inside the development container. Action candidates, including major
  upgrades and moved tags, create a reviewable PR; tool updates are advisory and
  incomplete checks fail the workflow. Publication uses verified changed files
  as literal Git pathspecs, not extension globs that can match no files.
* `.github/workflows/composer-updates.yml`: twice-daily/manual same-major
  application and tool updates with separate commits, package-only PRs and one
  consolidated major-upgrade tracking issue per base branch. Preserve runtime
  requirements, Symfony release lines, App/PAT PR authentication and issue-token
  separation; trusted refresh runs from the default branch when core CI fails on
  its own generated PR. Final application verification belongs to normal PR CI.
  See the [operator guide](../../../doc/GITHUB_WORKFLOWS.md#composer-package-updates).
* `.github/workflows/symfony-recipe-updates.yml`: daily/manual combined clean
  Flex recipe PRs and per-recipe conflict issues. Missing installations use
  isolated guarded attempts. Only file-copy installations without existing-file
  overwrites are automated; other configurators require manual review.
  Installation issues stay open until the default branch installs the recipe or
  removes the package. Issue creation, refresh and closure run only on the
  repository default branch; other branches still prepare PRs and reports without
  writing duplicate issues. Disconnect container verification stdin from the
  issue-list loop so every candidate is checked. Before updates, close matching
  issues when the installed recipe is current on the selected base or the
  package/recipe was removed. Keep uncertain issues open and fail verification;
  proposed PR updates do not authorize closure.

  Isolate runner attempts; block skipped or ignored files, protected paths and
  base movement. Runner-local checkpoints do not authorize committing a developer
  checkout. See the [operator guide](../../../doc/GITHUB_WORKFLOWS.md#symfony-recipe-updates).
* `scripts/ci/package-maintenance.sh`: host-side phase runner for the Composer
  and CVE workflows. Keep executable shell logic here rather than in workflow
  `run` blocks. Preserve named steps, environments, conditions, permissions and
  action-based builds/publication in YAML. Exercise extracted phases through
  their owning Composer/CVE regression suites, not real updates or commits. Its
  publication guard inventories source-to-HEAD, index, working-tree and
  non-ignored untracked paths separately, with renames disabled to check both
  endpoints. Preserve the exact package-path allowlist, regular-file checks and
  fail-closed Git handling; workflow `add-paths` is an additional boundary.
* `scripts/ci/ci-workflow-steps.sh`, `ci-reporting.sh`, `ci-job-overview.sh` and
  `standalone-workflow-steps.sh`: named phases for core CI commands, reporting,
  overviews and standalone workflow/bootstrap steps. Keep executable shell logic
  in these scripts or its existing owner, not inline YAML. Simple single
  commands may stay in YAML; pipelines, conditionals and command sequences
  belong in scripts. The CI gate regressions enforce single-command callers.
* `.github/actions/php-bootstrap/action.yml`: shared Compose development
  container setup, Composer download cache, optional installation, and version
  reporting.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Identify the intended behavior and affected events, jobs, and callers. Read
   the relevant Make targets, scripts, bootstrap inputs, and configuration
   before adding shell commands. Reuse existing checks rather than creating a
   second implementation. Ask before changing event coverage, required-check
   identities, permissions, or the policy for blocking tests/builds.
2. Preserve event and execution semantics. Check PR base-branch versus push
   branch filters, schedule timing in UTC, manual-run inputs, job/step `if`
   expressions, and concurrency groups/cancellation. Do not assume the default
   branch is named `main`. Consider same-repository PRs, fork PRs, pushes, and
   non-PR events explicitly; not every event supplies a pull-request payload.

   When triggers or recovery conditions change, compare the affected row in the
   [workflow trigger table](../../../doc/GITHUB_WORKFLOWS.md#when-workflows-run)
   and the detailed workflow guide with workflow events, job conditions, and
   recovery guard scripts. Update both documentation surfaces as needed;
   distinguish workflow runs from jobs that pass their eligibility checks.

   Docker, Composer and CVE maintenance use bounded `queue: max` concurrency per
   branch so later completion events do not replace pending recoveries. Queues
   hold at most 100 pending runs, including ineligible completion events;
   preserve existing source and base checks for runs that wait.

   Core CI, Dependency Review and CodeQL handle PR opens, new commits, reopens,
   edits, ready-for-review and conversion-to-draft events. All edits, including
   title and body changes, run normal validation and can cancel previous runs.
   Draft PRs skip substantive checks but both required jobs fail explicitly,
   since GitHub accepts skipped required jobs as successful. Ready PRs must run
   fresh checks. Keep the final job named `Validate CI result`. After a PR base
   change, wait for new required checks against that base before merging;
   rerunning an old run reuses its original event. Path filters or job renames
   can affect required checks; confirm repository rules when relevant rather
   than assuming they are defined in YAML.
3. Maintain the job dependency graph. In `main.yml`, `ci-summary` runs with
   `!cancelled()` and explicitly requires successful prerequisite results
   (skipped only for non-periodic jobs on `schedule` or explicit successful
   change selection). Tests and Docker builds depend only on successful change
   detection and run in parallel with prerequisite checks; external reporting
   needs both tests and the prerequisite gate. The final `ci-result` job needs
   the gate, analyzers, tests, Docker builds and reporting. It uses
   `!cancelled()` so superseded workflows release their concurrency slot, while
   failed prerequisites still reach the result checks. On draft PRs it fails
   after read-only checkout; the prerequisite gate is skipped. It is the required
   merge gate, so add every new blocking job to its `needs` and result checks. The
   informational `statistics` job is deliberately independent: retain its own
   summaries without making either gate wait for or consume its result. The
   `changes` job selects configuration, dependency security, Docker
   pins/updates, PHP analyzers, tests, builds, documentation and workflow
   validation independently on PRs, pushes and merge groups, using the
   [CI selection table](../../../doc/GITHUB_WORKFLOWS.md#choosing-the-validation-path).
   Both gates accept skips only after successful detection emits the exact
   category's `false` output. Empty/unknown flags are errors; Gitleaks remains
   required on non-scheduled validation events. Configuration steps also select
   Composer, runtime, Symfony YAML, Compose and tooling checks. Selected PHP
   jobs and PHPUnit still run whole suites, not changed-file-only subsets.
   Manual runs, unclassified paths, shared execution inputs and unclear diffs
   retain full validation. Periodic jobs need `!cancelled()` to run on schedules
   despite skipped change detection. When adding, removing, or renaming a
   prerequisite, update its `needs` entry and result checks/messages together.
   Development and production image builds have separate scan jobs. Each scan
   depends on its own successful build, so a failed sibling cannot prevent
   scanning. Use static target-specific job names so skipped jobs remain
   identifiable without matrix expansion. The final gate checks both builds and
   both scans independently; failed builds remain blocking and missing archives
   after successful builds remain scan failures. Check failure, cancellation,
   and skipped-job paths, not only success. Do not use `continue-on-error` or
   permissive result checks to make a failure appear green. Reporting upload
   failures must fail `report` and the required merge gate on eligible events.
   Only the informational job summary may be non-blocking.
4. Preserve shared setup contracts. Inspect all callers before changing
   `php-bootstrap` defaults or input names. Its boolean-like inputs are strings
   compared with `'true'`; preserve compatible caller values. The test job
   deliberately defers dependency installation and version reporting until after
   copying `.env.gh-actions` and generating JWT keys. The PHP runtime,
   extensions, and coverage driver come from the development Dockerfile, not
   runner PHP setup. `make install` ensures the generated configuration schema
   after dependency installation; bootstrap paths that skip installation must
   not invoke that check before dependencies exist. Keep service health checks
   and the dynamically assigned MariaDB host port reachable via
   `host.docker.internal` and forwarded into the PHP container. Do not copy CI
   environment files over a developer's local configuration merely to validate a
   workflow edit.
5. Keep runner and command assumptions explicit. Check PHP requirements in
   `composer.json` and actual tools/extensions in the bootstrap. Inspect
   Makefile environment detection: local and hosted project commands execute
   inside the Compose PHP development service through Make targets.
   `make ci-start` starts that service without the application entrypoint or
   dependencies, and `make ci-stop` must run with `always()` after consumers.
   Docker/Compose checks and GitHub platform actions run on the host. Preserve
   YAML anchors and aliases in `main.yml`; changing an anchored checkout or
   hardening step affects every alias. Core CI retries a failed checkout once
   after a 30-second delay using identical inputs; the retry remains blocking.
   Preserve full-history and reporting ref requirements, cancellation handling,
   and reporting's successful-checkout conditions. Retain suitable timeouts and
   intentional matrix `fail-fast` behavior; inspect all matrix variants affected
   by a shared change. Repository scripts require checkout first, including
   draft rejection and reporting selection. Keep checkout credentials disabled
   and leave dependency installation, downloads and uploads behind their
   existing gates. Review extracted scripts against the
   [shared script conventions](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
   and applicable language adapter, not only their workflow callers.
6. Preserve trust boundaries and least-privilege intent. Keep external actions
   SHA-pinned and runner hardening in place. Review permissions at workflow and
   job scope, checkout credentials, cache keys/restore scope, and shell handling
   of untrusted event values. Do not switch to `pull_request_target`, execute
   untrusted PR code with privileged credentials, or expose secrets to make a
   job work. Pass untrusted values through quoted environment variables instead
   of interpolating them into shell source; never inline `${{ github.* }}` or
   `${{ matrix.* }}` values in `run:`. Set `persist-credentials: false` on every
   checkout that does not push. A deliberate zizmor exception needs an inline
   `# zizmor: ignore[rule]` comment with the reason; rule-wide changes go in
   `.github/zizmor.yml`. Docker maintenance PRs require the configured App or
   PAT; never restore a `GITHUB_TOKEN` fallback. That token cannot push workflow
   changes or trigger PR CI. Missing routine-update credentials fail before
   bootstrap; PHP minor readiness remains advisory when PR credentials are
   absent. Keep setup instructions aligned with the [maintenance guide](../../../doc/GITHUB_WORKFLOWS.md#security-and-maintenance-workflows).
7. Preserve reporting and artifact contracts. External coverage/Sonar uploads
   are eligible on all PRs and successful `master` pushes, after both tests and
   `ci-summary` succeed. The reporting job must succeed for `ci-result` on
   eligible events; it is not a separate required-check context. `ci-result`
   expects reporting to be skipped on schedules, manual runs, merge groups and
   whenever tests were not selected. Each upload requires its optional token;
   upload errors fail the reporting job and workflow. Fork PRs run without
   secrets and skip uploads. Test-unaffected changes skip reporting because
   tests and artifacts are skipped. Keep core tests independent of those
   uploads. Verify producer paths match upload paths for coverage, analyzer
   reports, metrics, and SARIF; keep names unique across matrix jobs where
   required. Do not upload JWT keys, environment secrets, or unrelated workspace
   contents. Keep vulnerability thresholds and scan failure behavior unless a
   policy change is explicitly requested. Reuse
   `scripts/ci/ci-workflow-overview.sh` for standalone workflow overview tables
   rather than duplicating their rendering. Pass step outcomes and
   workflow-specific labels through quoted arguments, and keep the overview
   informational with `!cancelled()` and `continue-on-error`. The helper needs a
   successful checkout; if checkout fails, the summary cannot be rendered. Test
   the real workflow call sites and shared helper for successful, failed,
   skipped and unavailable steps without changing the underlying job results.
   When changing the shared CI change selector or its preview, preserve direct
   GitHub Actions output separately from Make-specific presentation; follow the
   [tooling output contract](../maintain-development-tooling/SKILL.md#workflow)
   and test both caller boundaries.
8. Update directly related contributor or AI guidance when CI commands or
   required checks change, including [AI rules](../../../doc/AI_RULES.md) and
   [required checks](../../../doc/REQUIRED_CHECKS.md) where applicable. Delegate
   pin verification to the action-update skill rather than duplicating that
   procedure. Do not push, dispatch workflows, or open a PR unless requested.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

* Inspect the diff and every affected caller, anchor alias, matrix variant,
  `needs` reference, condition, and artifact consumer. Trace expected outcomes
  for success, failure, skipped prerequisites, and events without secrets.
* Run the smallest relevant existing commands locally. For analyzer behavior,
  use `make phpstan` or `make psalm` instead of GitHub-formatted targets. For
  test behavior, use the [testing skill](../write-tests/SKILL.md); a targeted test
  does not verify coverage artifact generation. Exercise the report producer
  when changing its paths or upload contract.
* Workflow tooling that changes PHP commands or PHPUnit fixtures also needs PHP
  checks. ECS/type checks do not replace CodeSniffer or PHP Insights. Follow the
  [validation guide](../../../doc/TESTING.md#selecting-validation).
* For Compose validation changes, run these commands from the host:

  ```bash
  docker compose config --quiet
  docker compose -f compose.yaml -f compose.prod.yaml config --quiet
  ```

* `make lint-yaml` validates Symfony `config/`, not GitHub workflows. The
  action-update checker inventories pins, not job graphs or expression
  semantics. Run `make lint-workflows` for actionlint (including YAML anchors
  and aliases), ShellCheck on supported workflow shell steps, and separate
  action-validator schema checks of local action metadata. These checks do not
  execute jobs. Local composite Bash/sh bodies are parsed with PyYAML and
  checked using the pinned ShellCheck; GitHub expressions become placeholders.
  Unsupported shells fail explicitly. Do not report static validation as a
  successful workflow execution.
* For CI-selected local pre-PR checks, run `make pre-pr-checks` on the Docker
  host with development services running. It applies the CI change selector to
  the committed `BASE_SHA...HEAD_SHA` range (defaults: `HEAD^` and `HEAD`); it
  does not include uncommitted changes. Empty or uncertain comparisons retain
  full local validation.
* Run `make pre-pr-checks-all` to run every locally reproducible check
  irrespective of the selected range. It always includes both image builds;
  selected mode includes them when the Docker category is selected. Either
  target may overwrite generated reports. Image builds overwrite local image
  tags and require Docker Buildx and registry access.

  Neither target reproduces GitHub-hosted checks, including Dependency Review,
  the Symfony Security Checker action, Gitleaks, Trivy scans/SARIF uploads, and
  optional reporting. Scheduled and informational jobs are also excluded; the
  targets do not prove that a hosted workflow passed.
* When changing validator regression runners or their suite output, follow the
  [tooling validation rules](../maintain-development-tooling/SKILL.md#validation)
  for output-contract consumers and isolated fixtures. A passing
  `make lint-workflows` does not replace those checks or the existing Python
  type check when scripts or Python regression tests change. Inspect the
  selected `main.yml` configuration steps, not only the workflow validator's
  commands, before concluding that local validation covers CI.
* When an authorized push or PR produces a run, inspect affected job logs,
  matrix results, prerequisite gating, and expected artifacts. Separate runtime
  evidence from static review and local command results. Scheduled or
  manual-only workflows and unavailable fork/secret conditions remain unverified
  unless actually exercised; state those gaps explicitly.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
