# What is this?

<a id="what-is-this"></a>

This document describes which GitHub checks should block merging into `master`,
how stacked pull requests are merged, and how to configure and verify the
repository settings. The settings live in GitHub, not in the repository, so this
document is the source for what they should be.

For workflow triggers, execution graphs, job details, reports and local
reproduction, see the [GitHub workflow guide](GITHUB_WORKFLOWS.md). This document
stays focused on merge protection and repository settings.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Workflow overview](#workflow-overview)
    * [Current state](#current-state)
    * [Required checks](#required-checks)
    * [Protected branches](#protected-branches)
    * [Stacked pull requests](#stacked-pull-requests)
    * [Merge queue](#merge-queue)
    * [Changing required checks](#changing-required-checks)
    * [Troubleshooting](#troubleshooting)

## Workflow overview [ᐞ](#table-of-contents)

<a id="workflow-overview"></a>

Core CI in [`main.yml`](../.github/workflows/main.yml) aggregates its checks through
`Validate CI result`. The separate [`dependency-review.yml`](../.github/workflows/dependency-review.yml)
reports `dependency-review`. Require both; the core aggregate cannot cover a
separate workflow.

The [event tables](GITHUB_WORKFLOWS.md#when-workflows-run) and [job dependency graph](GITHUB_WORKFLOWS.md#job-dependency-graph)
explain which jobs run and how they reach the gate. Eligible external reporting
is enforced through `Validate CI result`, not a separate required context.
Scheduled maintenance, Scorecard and CodeQL are not additional required checks
under the current policy.

PR edits trigger fresh CI and Dependency Review, including title, body and base
changes. A metadata edit does not fix a validation failure. Draft PRs
deliberately fail both required jobs rather than letting GitHub treat skipped
jobs as successful. Marking a draft ready triggers fresh checks. After changing
the base branch, wait for new required checks against the updated base before
merging. Rerunning an old run does not refresh the original event's base.

## Current state [ᐞ](#table-of-contents)

<a id="current-state"></a>

The public GitHub API reports the following branch-protection settings. Bypass
actors and organization rulesets are not visible without admin access, so verify
those in the GitHub settings.

* No repository rulesets exist; `master` uses classic branch protection with
  enforcement for non-admins.
* The current classic protection permits force pushes and deletion. This differs
  from the recommended settings below; do not assume `master` is immutable.
* The required checks match the recommended set below and are both from the
  GitHub Actions app (`app_id` 15368): `Validate CI result` and
  `dependency-review`. The earlier per-job contexts were removed.
* Strict required status checks are enabled: a PR branch must be up to date with
  `master` before merging.
* Everything else is covered through `Validate CI result` or intentionally not
  required: `Detect changed files`, `Validate CI prerequisites`, the lint and
  security jobs, `Validate GitHub workflows`, the `Static analyzers (...)`
  matrix, `Check Docker image versions`, `PHPUnit tests`, the Docker builds and
  `External reporting`. `CodeQL` and the scheduled workflows are not required.

Re-inspect and update this section whenever the settings change.

## Required checks [ᐞ](#table-of-contents)

<a id="required-checks"></a>

The check names below are the exact check-run contexts reported on a real pull
request run, not workflow display labels.

* `Validate CI result` (`main.yml`): final aggregate gate. It needs the
  prerequisite gate, the lightweight analyzers, the analyzer matrix,
  `PHPUnit tests`, eligible `External reporting`, both Docker builds and their
  separate Trivy image scans, and fails unless all selected jobs succeeded.
  Skips require explicit successful category selection or the schedule policy;
  reporting additionally skips merge groups, manual runs and test-unaffected
  changes. The informational statistics job runs independently; this gate does
  not wait for it or consume its result. Its summaries remain visible in the
  statistics job, and the workflow run can continue after this gate completes.
* `dependency-review` (`dependency-review.yml`): separate workflow, so the
  aggregate gate cannot cover it.

Require only these two. Jobs behind the aggregate gate, including
`Validate CI prerequisites`, `PHPUnit tests` and the Docker builds, do not need
their own entries. Keep new blocking jobs covered by the aggregate's dependency
graph and result checks, explicitly identifying independent informational jobs;
a new variant of an already-covered matrix remains covered without a separate
branch-protection entry.

Rules for this set:

* PRs, pushes and merge groups select independent validation categories using
  the [CI selection table](GITHUB_WORKFLOWS.md#choosing-the-validation-path). Both
  gates accept a job's skip only after `Detect changed files` succeeded and
  emitted the exact category's `false` flag. Missing/unknown flags fail.
  Markdown-only changes run documentation checks and Gitleaks; analyzer-only
  changes run PHP checks without PHPUnit or image builds. Other selected PHP
  jobs still run full suites, not changed-file-only subsets.
* Empty, unclear or failed diffs, manual runs, shared execution inputs and
  unclassified paths retain full validation. Renames include both paths, so code
  moved to Markdown still selects PHP checks and tests. Gitleaks remains enabled
  on every non-scheduled validation event; separate Dependency Review and CodeQL
  retain their own triggers. Required check names are unchanged.

* Every new job in `main.yml` must be added to the `needs` of `ci-result`
  (directly or through a job that is), or it is not part of the merge gate.
* A job skipped because the gate failed counts as passing for GitHub. This is
  safe only while the gate itself is required and fails first.
* If requiring a matrix job directly instead of through the aggregate, each
  expanded name needs its own entry. The current policy uses the aggregate, so
  adding a matrix target does not require a new required context.
* Select the GitHub Actions app as the source of each check, so a third-party
  app cannot satisfy it by reporting the same name.
* `External reporting` is eligible on PRs and successful `master` pushes and is
  enforced through `Validate CI result`, not a separate required context. Its
  job condition explicitly checks successful prerequisite and test jobs,
  allowing intentionally skipped upstream checks without bypassing failures or
  workflow cancellation. Its job must succeed even when optional upload tokens
  are absent; individual uploads still skip without their tokens.
* The scheduled runs of `main.yml` and `vulnerability-scan.yml` are not pull
  request checks and must not be required.
* Per-job entries (lint, security, Gitleaks, pin verification, PHPUnit, Docker
  builds) would be redundant with `Validate CI result`; do not reintroduce them
  when updating branch protection.

## Protected branches [ᐞ](#table-of-contents)

<a id="protected-branches"></a>

* Protect `master` first, with the required checks above, no force pushes, and
  no deletion. Prefer a repository ruleset over classic protection, and keep
  bypass actors to the minimum, such as the repository administrators. To
  migrate, create the ruleset for `master` in `Settings > Rules`, set it to
  `Evaluate` first, check the insights for unexpected blocks, switch it to
  `Active`, and only then delete the classic rule.
* Do not protect feature branches. Pull request CI covers any base branch
  (`pull_request` has no branch filter), so ready stacked pull requests are
  tested without protecting their bases. Protecting them would also block the
  force pushes needed to rebase a stack.
* Do not use broad patterns such as `chore/*` or `chore(ci)/*` for stack bases.
  If one is ever needed, allow force pushes and deletion for it, and verify that
  ordinary pushes, rebases, and Dependabot or other automation still work on a
  throwaway branch before relying on it.
* Require branches to be up to date before merging into `master`. This ensures
  required checks cover the current base, but base updates can require another
  branch update and CI run. CI selects validation categories from the changed
  paths; it does not necessarily run every job.

## Stacked pull requests [ᐞ](#table-of-contents)

<a id="stacked-pull-requests"></a>

1. Keep later pull requests in the stack draft while their parents are pending;
   ask the user to mark them draft if the user creates them. Draft status alone
   does not stop Actions. The workflows skip substantive draft checks and run
   brief failing required gates. Already-running checks may continue until
   superseded; this behavior requires the updated workflows in the PR.
2. Merge the parent pull request first, into `master`.
3. Retarget its child pull request to `master`. GitHub does this automatically
   when the parent branch is deleted on merge.
4. Rebase the child onto the updated `master` and force push with
   `--force-with-lease`. With a squash or rebase merge of the parent, use
   `git rebase --onto master <old-parent-tip>` so the parent commits are not
   replayed.
5. Mark the child ready for review when it is next in line. Wait for fresh
   successful `Validate CI result` and `dependency-review` runs on the rebased
   child and current base before merging it. Do not rely on skipped checks,
   earlier runs, or the absence of a pending check. If `master` advances before
   the merge, rebase and push the child again, then wait for the required checks.
6. Repeat for the next child, keeping later PRs draft until their turn.

Never merge a child into its parent's branch as a substitute for retargeting.

## Merge queue [ᐞ](#table-of-contents)

<a id="merge-queue"></a>

The merge queue is not enabled by these workflow changes. Both `main.yml` and
`dependency-review.yml` handle `merge_group: checks_requested`, retaining
`Validate CI result` and `dependency-review` as the required contexts. Change
detection selects affected categories from the queue's base/head diff; unknown
or empty comparisons retain full validation. The pinned Dependency Review v5
action natively compares the payload's `merge_group.base_sha` and
`merge_group.head_sha`; it does not require a PR payload or custom ref
overrides. Its vulnerability policy and read-only permissions remain unchanged.

Native merge-group support was verified in the [pinned action's ref selection](https://github.com/actions/dependency-review-action/blob/a1d282b36b6f3519aa1f3fc636f609c47dddb294/src/git-refs.ts).
Offline workflow regressions protect both triggers and the required-check
contracts; they do not verify GitHub's dependency-graph comparison API.

Before relying on a merge queue:

* Merge the workflow changes into the target branch first.
* Obtain approval to enable the queue in GitHub settings; retain both required
  contexts from the GitHub Actions app.
* Run a test pull request through the queue and verify both required contexts
  report for the queue's merge commit, not just the PR head.
* Inspect Dependency Review logs for a successful base/head comparison and core
  CI for successful tests and both image builds. Test failure handling before
  relying on automatic merges; missing or failed checks must block.

Queue configuration and hosted merge-group execution remain unverified until
that live test is completed.

## Changing required checks [ᐞ](#table-of-contents)

<a id="changing-required-checks"></a>

1. Change the workflow first and let it run on a pull request, so the new check
   context exists and is selectable in GitHub.
2. Read the exact contexts from the run, for example with
   `gh api repos/tarlepp/symfony-flex-backend/commits/<sha>/check-runs` and look
   at the `name` and `app.id` fields.
3. Add the new required check, merge the workflow change, and only then remove
   the old context. Renaming a job without this order leaves the pull request
   waiting forever for a check that no longer reports.
4. Compare the result with the live settings:
   `gh api repos/tarlepp/symfony-flex-backend/branches/master/protection` and
   `gh api repos/tarlepp/symfony-flex-backend/rulesets`.
5. Update this document in the same change.

## Troubleshooting [ᐞ](#table-of-contents)

<a id="troubleshooting"></a>

* `Validate CI result` fails after a skipped job: a skip is accepted only when
  `Detect changed files` succeeded and emitted `false` for that job's category
  (or under scheduled periodic-only coverage). Unknown outputs, failed
  detection, and unexpected skips fail the gate. Gitleaks skips are never
  accepted on ordinary validation events. Inspect detection outputs and the
  first failed or cancelled prerequisite.
* A required check stays pending forever: the context no longer reports, usually
  after renaming a job or workflow. Follow the order in [Changing required checks](#changing-required-checks)
  and remove the old context from branch protection.
* `CodeQL` fails with a default-setup conflict: `codeql.yml` and GitHub's CodeQL
  default setup cannot both be enabled. Disable one of them.

---

[Back to previous](README.md)
