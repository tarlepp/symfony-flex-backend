---
name: update-dependencies
description: Update application and tool Composer dependencies using this repository's update and validation workflows.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when updating or reviewing application or tool Composer
dependencies and their lockfiles. Do not use it to add unrelated dependencies;
follow the feature-specific skill and repository rules when a feature requires a
new package. For coordinated changes to the supported PHP runtime baseline, use
[update-php-runtime](../update-php-runtime/SKILL.md).

For image updates, use [update-docker-images](../update-docker-images/SKILL.md).
For Action pins and standalone workflow tool declarations, use
[update-github-actions](../update-github-actions/SKILL.md). Use the relevant skills
together when an approved update spans multiple scopes.

For a reported CVE or failing vulnerability gate, start with [fix-cve](../fix-cve/SKILL.md)
for artifact evidence, package-only scope, and CI-backed remediation proof, then
use this skill for the affected package update mechanics. Its CVE validation
guidance takes precedence over this skill's general local checklist.

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Update order](#update-order)
    * [Workflow](#workflow)
    * [Validation](#validation)

## Update order [ᐞ](#table-of-contents)

<a id="update-order"></a>

For routine Composer dependency updates, update the tool dependencies under `tools/`
first. Validate and commit those changes separately before updating the main
application dependencies in the root `composer.json` and `composer.lock`. Do not
combine tool and application dependency updates in the same commit. Ask for
approval immediately before that commit and wait before committing or starting
the main dependency update. If no tool updates are available, state that and
proceed without an empty commit.

For a bounded CVE fix, update only affected tool and application packages and
necessary dependencies; do not upgrade unrelated tools first. If both tool and
application changes are required, preserve their separate-commit rule and obtain
commit approval before proceeding past that boundary.

For a coordinated PHP baseline change, follow [update-php-runtime](../update-php-runtime/SKILL.md)
instead of splitting the root and tool platform definitions into inconsistent
intermediate commits. This exception does not combine unrelated tool and
application package upgrades.

Standalone Symfony Flex recipe updates are configuration/scaffolding updates,
not Composer package upgrades; this tool-first ordering does not apply to them.
Follow [update-symfony-recipes](../update-symfony-recipes/SKILL.md) without upgrading
packages.

Keep version-only Composer updates in the owning manifests and lockfiles. Do not
rewrite executable scripts or update tests to match the current real release. A
required script or compatibility change is separate implementation work, not an
automatic consequence of approving a version bump. The [tooling test conventions](../../../doc/TESTING.md#command-output-contracts)
distinguish synthetic comparison fixtures from production pin validation.

For twice-daily/manual automation, use **Actions > Update Composer packages** as
described in the [operator guide](../../../doc/GITHUB_WORKFLOWS.md#composer-package-updates).
It covers the root and all tool projects, preserves runtime requirements and the
Symfony release line, and may advance exact pins to stable same-major releases.
Discovery must reuse `make check-dependencies-latest`,
`make check-dependencies-minor` and `make check-dependencies-patch` with
`DEPENDENCY_OPTIONS='--format=json --locked'`; only the major-tracking inventory
adds `--all --ignore-platform-reqs`. Do not add a parallel outdated checker.
Scripts/plugins are disabled to prevent forwarding and recipe edits. Automation
fixes `COMPOSER=composer.json`, rejects symlinked manifests, lockfiles and tool
directories, and resolves updates with `--no-install`; do not bypass these
boundaries or rewrite executable scripts for a routine package update. Tools are
validated and committed separately before application updates. Generated PRs
contain only Composer manifests/lockfiles, preserve the PR template and leave
application verification to normal PR CI. Never describe preparation as final
validation. If core CI fails on an open, same-repository bot-generated Composer
update PR targeting the default branch, the workflow reruns package discovery
from trusted default-branch code and refreshes the same PR without checking out
or executing PR code. One branch-scoped consolidated issue tracks stable major candidates,
not individual issues per package; its bot-managed body is refreshed before
resolution. Keep this policy generic rather than pinning package names/versions.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Identify the dependency scope and requested update range. Check
   `composer.json` and `composer.lock` for application dependencies and
   `tools/*/composer.json` and their lockfiles for Composer tools. Read
   `symfony.lock` when Symfony recipes may be affected. For updates spanning
   images or Actions, also inspect the files identified by their dedicated
   skills. If the scope or acceptable version range is unclear, ask before
   making a broad update.
2. Check the existing update procedures before changing versions: Inspect root
   Composer scripts and plugin forwarding before choosing a command. This
   project's `post-update-cmd` runs `make update-tools` and auto-scripts, and
   `extra.bamarni-bin.forward-command` is enabled. A targeted package argument
   alone does not guarantee that only that package's files change. Plan for
   these side effects and review tool lockfiles as well as the root lockfile. If
   a scoped update requires suppressing scripts or forwarding, check the
   installed tooling's supported controls, state what will be skipped, and
   perform the necessary autoload/cache/validation steps explicitly. Do not
   silently disable plugins or security checks, or rerun the broad update hook
   merely to finish a focused update.

   * Application Composer dependencies: use `make check-dependencies-patch`,
     `make check-dependencies-minor`, or `make check-dependencies-latest` to
     inspect available updates. Use `make update` only for an explicitly
     requested broad update; for a focused update, run Composer's package-level
     update command inside the PHP development container.
   * Composer tool dependencies: inspect the relevant `tools/*/composer.json`
     and lockfile, and use `make update-tools` only when the requested scope
     includes those tools.
   * Symfony Flex recipes: follow [update-symfony-recipes](../update-symfony-recipes/SKILL.md)
     for inspection with `composer recipes`, targeted updates, conflict
     handling, and validation. Do not assume a package upgrade also updates its
     installed recipe.
   * Docker images: follow [update-docker-images](../update-docker-images/SKILL.md)
     for image selection, multi-platform digest pinning, and validation.
   * GitHub Actions: follow [update-github-actions](../update-github-actions/SKILL.md)
     for the existing update-check script, verified SHA pins, composite-action
     coverage, and workflow-specific validation.
3. Review the proposed version changes against the current constraints and
   supported PHP/Symfony versions in `composer.json`, package compatibility,
   security advisories, and relevant upstream changelogs. Do not widen
   constraints, cross a major version, or update unrelated packages unless the
   request requires it. Keep Symfony packages aligned with the configured
   Symfony version.
4. Review generated lockfile and recipe changes. Keep lockfiles in sync with
   their manifest, inspect changes to `symfony.lock` and recipe-generated
   configuration, and retain only changes required by the requested updates. Do
   not hand-edit lockfiles or replace dependency management with manual version
   pinning.
5. Include dependency scopes and versions changed, plus notable compatibility or
   recipe changes, in the handoff.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

* For Composer changes, run `make composer-validate`, `make check-security`, and
  `make run-tests`.
* For Docker and GitHub Actions updates, run their documented pin/update checks
  and relevant CI checks.
* For Composer automation changes, run `make lint-workflows`, including its
  offline Composer/issue suite and real network-disabled solver fixture, plus
  Python lint/type checks. Hosted scheduling, credentials and actual publication
  remain unverified until explicitly exercised; do not dispatch without approval.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
