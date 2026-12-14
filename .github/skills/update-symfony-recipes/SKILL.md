---
name: update-symfony-recipes
description: Inspect Symfony Flex recipe status and missing-recipe proposals or update installed recipes, preserving project customizations and validating affected configuration.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when inspecting recipe status, reviewing missing-recipe
installation proposals, or updating already-installed Symfony Flex recipes.
Recipe changes affect application scaffolding and `symfony.lock`; they are
separate from upgrading Composer package versions. Do not perform dependency
upgrades unless separately requested.

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Inspecting recipes](#inspecting-recipes)
    * [Workflow](#workflow)
    * [Validation](#validation)

## Inspecting recipes [ᐞ](#table-of-contents)

<a id="inspecting-recipes"></a>

Run Composer commands from the repository root inside the PHP development
container. From the host, open a shell with `make bash` or use
`docker compose exec -T php composer ...`.

To select one outdated recipe, or apply a named recipe using the same fail-closed
inspection as CI, run from the repository root on the Docker host with the PHP
service running:

```bash
make recipe-update
make recipe-update RECIPE=vendor/package
```

The interactive menu accepts `0` to cancel. Non-interactive use requires an
explicit `RECIPE` or a selection supplied on standard input.

The command requires a clean tracked tree. Interactive use checks it before
discovering recipes and again before updating the selected recipe. The command
stages Flex's changes and lists changed files with their staged or unstaged
status; it never commits. Conflict output highlights unmerged paths when color
is enabled. A failed update can leave staged changes or conflicts for review.
The same command also works inside the PHP development container.

Preflight conflicts stop before Flex applies or stages changes. Local output
states this explicitly and gives the package-specific inspection and direct
update commands. Direct Composer updates bypass the Make guard; review protected
paths and preserve project customizations before choosing that route.

Local updates do not use CI's publication path allowlist: valid recipe-managed
paths, including root-level configuration, Docker, workflows, assets, and AI
guidance, can reach Flex and leave conflicts visible for manual resolution.
Review all resulting changes before accepting them. Clean-tree, path-traversal,
Git-metadata, symlink, ignored-file, absent-file, and untracked-file overwrite
checks still apply. CI retains its stricter publication path allowlist.

```bash
composer recipes --help
composer recipes:update --help
composer recipes
composer recipes --outdated
composer recipes vendor/package
```

`composer recipes` lists recipes and available updates; it does not apply them.
The package-specific command reports the installed recipe, latest recipe,
history links, managed files, and the suggested update command. Read those
details and inspect the relevant upstream changes before applying an update. Use
`composer.json` and `composer.lock` for package compatibility and `symfony.lock`
for installed recipe metadata. A recipe's version is not the installed package
version.

Check the installed command help rather than assuming flags exist. In
particular, do not invent a dry-run option for `recipes:update`.

The [Symfony recipe maintenance workflow](../../../doc/GITHUB_WORKFLOWS.md#symfony-recipe-updates)
can propose a combined PR for clean updates and guarded missing-recipe
installations during daily or manual runs. Missing installations support
file-copy recipes without overwriting existing files; other configurators need
manual review. Only default-branch runs create, refresh or close conflict issues.
Installation proposals need configuration and security review. Its job summary
highlights observed conflict paths and publication outcomes. Issues and combined
PRs identify runner-observed unmerged paths; they do not include conflicted
changes. Runner-only isolated attempts and automated publication do not
authorize staging, committing, or dispatching from a developer checkout. When
automation reports conflicts or stops on ignored or skipped paths, protected
files, or missing baselines, inspect the logs and handle the affected recipe
manually under the safeguards below.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Confirm the requested packages and scope. Listing outdated recipes does not
   authorize updating all of them. Prefer one explicitly named recipe at a time
   so its changes and failures can be reviewed independently.
2. Inspect `git status --short`, staged and unstaged changes, and untracked
   paths before running the updater. The installed Flex updater requires both
   tracked working-tree changes and the index to be clean, although its error
   message mentions only the index. Its check ignores untracked files; inspect
   those for collisions with recipe-managed paths yourself. Never discard,
   stash, stage, or commit unrelated user work to satisfy this prerequisite. If
   tracked changes block the update, explain and ask the developer how to
   proceed. Do not create a checkpoint commit without authorization.
3. Read the recipe's affected files and the current application customizations
   before applying it. Recipe-managed files can include `.env`, package
   configuration, service wiring, routes, entry points, test configuration,
   Docker files, and AI instruction files such as [AGENTS.md](../../../AGENTS.md)
   and [CLAUDE.md](../../../CLAUDE.md). Upstream template changes are proposed scaffolding,
   not permission to overwrite project architecture, security policy, or
   repository instructions. For AI guidance conflicts, integrate applicable
   upstream advice into existing guidance rather than dropping it wholesale.
   Omit assumptions about unused components and adapt commands, configuration,
   and testing advice to installed capabilities and project conventions.
4. Run `composer recipes:update vendor/package` inside the PHP development
   container. With no package argument the command selects a recipe
   interactively; do not use that as an unattended bulk update. The command
   applies a patch against the installed recipe baseline and automatically
   stages patched files and `symfony.lock`. It does not create a commit in this
   repository. `--no-changelog` only suppresses changelog generation; it is not
   a preview or safety option.
5. Read all command output, including warnings and changelog information.
   Inspect `git status --short`, `git diff --cached`, and `git diff`. The
   updater can return success while reporting merge conflicts; check
   `git diff --name-only --diff-filter=U` and review affected files for conflict
   markers. Resolve conflicts by integrating required upstream changes with the
   existing project behavior, not by accepting an entire side blindly. Stage
   only reviewed, in-scope conflict resolutions when needed. Do not commit
   unless explicitly requested.
6. Review skipped paths as well as applied patches. The updater cannot detect
   changes to files copied from a package and reports those separately. Updates
   to files already absent from the application can be skipped, with an offer to
   save their diff to a patch file. Review whether those changes belong in a
   project-specific replacement rather than blindly restoring a deliberately
   removed file. Review warnings about files shared by multiple recipes. Remove
   only temporary review artifacts created by this task once they are no longer
   needed.
7. If the installed baseline is missing, too old, or cannot be patched, Flex may
   suggest `composer recipes:install vendor/package --force -v`. Do not
   automatically take that fallback: `recipes:install` reinstalls scaffolding
   and `--force` can overwrite customized files. Inspect
   `composer recipes:install --help`, explain the affected files, and obtain
   explicit approval before a forced reinstall. Do not use `--reset`, delete
   `symfony.lock`, or hand-edit recipe references to manufacture an update.
8. Preserve `APPLICATION_CONFIG` JSON-backed settings, environment overrides,
   dependency-injection conventions, and security guards. Follow
   [update-application-configuration](../update-application-configuration/SKILL.md)
   for configuration integration and other task-specific skills when generated
   code changes. Recipe application alone does not prove the upstream defaults
   suit this application. Inspect any manifest, script, or dependency-lock
   changes and explain necessary changes instead of broadening into a package
   upgrade.
9. Validate and finish reviewing one recipe before starting another. A prior
   update leaves tracked changes, so the next invocation may be blocked. Ask how
   to checkpoint completed work if required; do not auto-commit or stash it. The
   tool-first ordering in the dependency skill applies to Composer package
   upgrades, not standalone recipe updates.
10. Update relevant setup or behavior documentation when an adopted recipe
    change affects contributors or deployments. Report the packages and recipe
    references changed, preserved customizations, conflicts or skipped paths,
    validation results, and staged versus unstaged state. A metadata-only
    `symfony.lock` update can be legitimate even when no application files need
    changes; inspect it rather than assuming failure.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

* Rerun `composer recipes vendor/package` to confirm the resulting recipe
  status. This verifies recorded metadata, not correctness of merged files.
* Run `git diff --check` and `git diff --cached --check`, check for unmerged
  paths, and review both staged and unstaged changes. Do not treat a zero
  updater exit status as proof of a conflict-free update.
* Use `make composer-validate` if Composer metadata changes. Validate affected
  Docker configuration from the host without recreating services.
* Do not disable safeguards or overwrite local secrets to make validation pass.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
