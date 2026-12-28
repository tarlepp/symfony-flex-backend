# What is this?

<a id="what-is-this"></a>

Shared workflow guidance for repository skills. Individual skills should link
here for common preparation, validation, and handoff rules, and keep only their
task-specific workflow and checks.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Using repository instructions](#using-repository-instructions)
    * [Preparing a change](#preparing-a-change)
    * [Defining the contract](#defining-the-contract)
    * [Feature and bug workflows](#feature-and-bug-workflows)
    * [Running and validating changes](#running-and-validating-changes)
    * [Updating documentation](#updating-documentation)
    * [Handoff](#handoff)

## Using repository instructions [ᐞ](#table-of-contents)

<a id="using-repository-instructions"></a>

Before applying a skill, read the [repository instructions](../copilot-instructions.md)
and [AI rules](../../doc/AI_RULES.md), following the canonical inventory and reading
order in the [README](../../README.md#ai-assisted-development). Follow those repository-wide
rules alongside the task-specific workflow in the skill.

## Preparing a change [ᐞ](#table-of-contents)

<a id="preparing-a-change"></a>

* Work in the user's existing checkout, including when preparing stacked PRs. Do
  not create a separate Git worktree or clone unless the user explicitly
  requests one. If existing work prevents a safe branch switch, stop and ask how
  to proceed in that checkout; do not create another directory as a workaround.
* Inspect staged, unstaged, and untracked changes before editing. Preserve
  unrelated work; ask if it conflicts with the task. Tool-specific clean-tree
  requirements and generated-file handling belong in the relevant skill.
* Before every state-changing Git or GitHub operation, ask the user to approve
  that specific imminent operation and wait for an explicit response. This
  includes staging or unstaging paths, creating or switching branches, fetching
  refs, rebasing, each standalone commit or amend, and each push. It also
  includes creating, editing, closing, merging, retargeting, or changing the
  draft status of a PR; posting or resolving comments; and triggering or
  rerunning workflows. Describe the action, target, affected paths or refs, and
  material side effects before asking. Read-only Git and GitHub inspection does
  not need this approval.

  Ask again for each operation even if the original request, a plan, an earlier
  approval, or a skill mentions it. A combined request does not replace separate
  confirmations for staging, committing, and pushing. Do not combine separately
  approvable operations in one command, such as `git pull --rebase`. A specific
  approved rebase may automatically replay its commits; each later continuation,
  skip, or abort requires a separate confirmation, as does staging conflict
  resolutions. Stop on unexpected state and seek a new decision. Leave completed
  changes uncommitted and unpushed until individually approved.

  Agents that cannot ask the user directly must return the pending operation and
  context through their caller to the user-facing lead and wait for the user's
  response. Preserve stricter role and tool restrictions: approval does not grant
  a specialist permission to publish or take actions outside its role. These
  instructions guide AI behavior; they are not a technical access-control
  boundary and cannot enforce compliance in every client. CI automatically
  triggered by an approved operation is a side effect to disclose, not a
  separate AI-initiated action.
* Never run destructive Git commands that discard uncommitted changes, such as
  `git checkout -- .`, `git reset --hard`, or `git clean -fd`, without explicit
  user approval immediately before the specific command. Describe the affected
  paths and possible data loss. Approval does not override higher-priority
  restrictions or permit an agent to exceed its role.
* Before making task changes, propose the pull request title and create a new
  task branch following the [repository naming conventions](../../doc/DEVELOPMENT.md#branch-names-and-pull-request-titles).
  The branch and title use the same type, scope, and change summary in their
  respective formats. Do not stage pre-existing work.
* Inspect the current branch and relevant local and remote-tracking branches
  before creating a task branch. If the proposed task branch already exists, or
  a new task starts on a non-`master` branch, stop and ask the user whether to
  create a fresh branch with a different name, explicitly reuse an existing
  branch, or stop. Explain the current branch, proposed base, and relevant
  existing work; never silently reuse or overwrite a branch. An explicit reuse
  decision applies only to that task and does not authorize commits or pushes.
* Create a new task branch from the approved, up-to-date local base branch,
  including when the base is a stacked parent. Verify the local base against its
  relevant remote when one exists; remote-tracking refs may be stale. Obtain
  separate approval before fetching, switching, or updating the base.

  Follow the rebase and worktree safeguards below; do not use `git pull` as a
  shortcut. If the base has no remote or cannot be verified, report that state
  and ask before proceeding.

  Once the approved local base is checked out, create the branch with
  `git checkout -b <name>` after separate approval. Do not pass a remote ref as
  the start point, because it can configure the task branch to track the base
  instead of its own remote branch.

  Before the first push, confirm the intended remote is `origin`, then obtain
  approval for that specific push. Use `git push -u origin HEAD` to publish the
  new branch and set its upstream. If another remote is intended, ask before
  using it. Branch creation and push approval remain separate decisions.
* When a change touches only documentation (Markdown files and docs-only
  guidance text, with no code, workflow, configuration, or script changes), the
  branch must be named `chore(docs)/<short-kebab-case-description>` and the pull
  request title must be `Chore(docs) - <concise change summary>`. When that
  documentation is only AI guidance, use
  `chore(ai)/<short-kebab-case-description>` and
  `Chore(ai) - <concise change summary>` instead. Examples include `AGENTS.md`,
  `CLAUDE.md`, `.github/agents/`, `.github/skills/`,
  `.github/copilot-instructions.md`, `doc/AI_RULES.md`, `doc/FEATURE_AGENTS.md`,
  `doc/AI_AGENTS_AND_SKILLS.md`, and `doc/AI_AGENT_CLIENT_SETUP.md`. Do not use
  `docs/...` or another type or scope for such changes. Changes that mix
  documentation with other areas, or AI guidance with other documentation, use
  the scope of the broader area (`docs` for the latter) or the functional change.
* Decide the base branch before creating the task branch and state it in the
  proposal. The default base is `master`. If the user names another base branch,
  or the current branch is not `master` and has unmerged work for another task,
  treat the change as a stacked PR: confirm the intended parent branch with the
  user instead of guessing, and report it at handoff with the PR base to use
  (the parent branch, retargeted to `master` once the parent merges). Never base
  a task on a branch just because it is checked out. For advice on PR structure,
  see [plan-pull-requests](plan-pull-requests/SKILL.md).
* For a sequence of stacked PRs, treat each PR as a separate task: create a
  fresh branch for each step, based on its intended parent branch. Do not continue
  a later step on a branch already used for an earlier PR. Open later PRs as
  drafts while they await earlier PRs, or ask the user to mark them draft if the
  user creates them. Mark each ready only when it is the next PR for review and
  validation. Follow the [stacked PR procedure](../../doc/REQUIRED_CHECKS.md#stacked-pull-requests)
  for required checks and retargeting. When the parent is rebased or amended, rebase
  the children with `git rebase --onto <new-parent> <old-parent-tip>`.
* Always use rebase instead of merge when updating or synchronizing task
  branches with their base, parent, or remote branch. Obtain separate approval
  for fetching and rebasing before each operation; never use `git merge` or
  plain `git pull`, and do not create merge commits for branch synchronization.
  Preserve the worktree and branch-approval safeguards in this section. If a
  rebase requires rewriting published history, obtain explicit approval before
  force-pushing and use `git push --force-with-lease`, never `--force`. This
  rule does not change the repository's pull request merge settings. For
  conflict inspection, semantic resolution, and restacking safeguards, use
  [resolve-git-conflicts](resolve-git-conflicts/SKILL.md). That skill does not authorize
  Git mutations or expand an agent's role.
* Apply the new-branch rule to separate follow-up enhancements too, even when
  they concern the same files or topic as the previous task. Reserve branch
  reuse for corrections to the same PR or an explicit user request to reuse it
  for the new task. Prior approval to reuse a branch does not carry over. When
  asking about existing work, propose a fresh branch for a new task rather than
  recommending continued work on an already published PR branch.
* If the worktree already contains uncommitted changes, or the current branch
  already has commits for this task that are present on its remote, stop before
  switching branches or changing files and ask the user how to continue. State
  what you found and offer safe choices appropriate to the situation; do not
  stash, commit, reset, or move existing work without approval.

  For example, unrelated untracked files still require this decision even when
  they do not overlap the task. If the user chooses to preserve them and
  continue, leave them untouched and verify that the intended branch switch is
  safe. Ask separately for approval immediately before the switch.

  If unrelated changes are staged, keep them out of the task commit. Ask how to
  proceed; do not unstage them without separate approval. Before a commit,
  inspect the index and ensure it contains only changes authorized for that
  commit. Approval to preserve existing work does not authorize staging or
  committing it.

  If existing edits overlap a task file and cannot be separated safely, stop and
  ask for a decision rather than overwriting them or guessing which parts belong
  to the task. On a resumed task, retain its original baseline and accumulated
  task changes; do not treat earlier task edits as unrelated work.
* Before framework-dependent work, check `composer.json` for supported PHP and
  package constraints, `composer.lock` for locked versions, and `symfony.lock`
  for Flex recipe metadata. Do not treat recipe versions as installed package
  versions or assume an uninstalled component is available. If a command's
  behavior depends on the installed tooling, inspect its help or installed
  implementation; the vendor directory can differ from the lock.
* Read the affected implementation, configuration, callers, and nearby tests.
  Trace the actual behavior boundary before editing; use existing code and
  supported package contracts over remembered defaults or outdated docs.
  Individual skills identify the concrete files and boundaries to inspect.
* Reuse existing helpers and extend the appropriate implementation rather than
  adding a parallel pattern. Keep changes within the requested scope.

## Defining the contract [ᐞ](#table-of-contents)

<a id="defining-the-contract"></a>

Establish the inputs, outputs, defaults, failure behavior, and compatibility
requirements affected by the change. Ask before resolving unspecified choices
that alter API, CLI, schema, security, or deployment behavior. Preserve existing
contracts and security guards unless the requested change explicitly requires an
approved adjustment. Each skill lists its domain-specific decisions and
safeguards; do not replace them with generic assumptions.

## Feature and bug workflows [ᐞ](#table-of-contents)

<a id="feature-and-bug-workflows"></a>

For new features and bug fixes, use a test-driven red–green–refactor loop:

1. Establish the expected behavior and acceptance criteria. For a bug with an
   insufficient description, ask the user for the missing symptom and expected
   result. Use the existing lead and approval route when applicable.
2. For a bug, delegate focused non-production reproduction to `bug-reproducer`
   and retain its observed commands and results. If reproduction or required
   context is unavailable, report the blocker instead of inventing evidence.
3. Before editing, follow the branch, base, and pre-existing-work rules above.
   Reuse a task branch only when authorized; a new task normally needs a new
   branch even when an unrelated branch is checked out.
4. Write and run an executable failing test at the highest feasible behavior
   boundary. Verify that it fails for the intended missing behavior or defect,
   not a setup error. For a bug regression, mark it temporarily as WIP without
   skipping it; remove the marker before delivery. If a valid red test cannot be
   run, stop and report the evidence gap rather than claiming success.
5. Make small changes until the test passes, then refactor while preserving
   behavior. Run affected tests after each relevant change. Iterate with
   `code-reviewer` and `refactoring` on actionable findings; the implementer
   owns edits and the reviewers remain read-only.
6. Before staging task changes, invoke both reviewers on the complete task diff,
   including new files, and resolve actionable findings. If later changes
   invalidate either review, rerun the affected review before staging or
   committing. Report a blocker if a required review or delegation is unavailable.
   These reviews do not replace independent verification, and staging and
   committing still require separate user approvals.

   Retain each final review's findings, disposition, and reviewed task contents.
   Both reviewers must finish without unresolved actionable findings; explain
   why any optional refactoring was not applied.

For bounded delegation and return routes, follow the [agent workflow](../../doc/FEATURE_AGENTS.md#tdd-and-review).
Outside that workflow, the implementation agent invokes the hidden workers
directly when the client supports it. Preserve host and role restrictions; do
not bypass them or claim a review that did not occur. Documentation-only
guidance changes are not feature or bug implementation.

## Running and validating changes [ᐞ](#table-of-contents)

<a id="running-and-validating-changes"></a>

* Run project commands from the repository root inside the running PHP
  development container or IDE Dev Container. Host Make targets forward
  application tooling into the container, including in CI. From the host, use
  `make bash` or `make fish` for direct commands; if containers are stopped,
  start them with `make start`. Non-interactive commands can use
  `docker compose exec -T php <command>`. Never silently run project tooling on
  the host when Docker is unavailable. Docker inspection, Compose validation,
  and image builds run from the host, as described by the relevant skill.
* Add or update tests for behavior changes. For PHPUnit tests, use [write-tests](write-tests/SKILL.md)
  for test selection, fixtures, test doubles, runner commands, and test-writing
  practice.
* For shell and Python tooling regressions, use [maintain-development-tooling](maintain-development-tooling/SKILL.md)
  and the owning script's existing tests. Other skills should state only
  task-specific behaviors, references, and boundaries that tests must cover.
* Run the smallest relevant tests first. For wiring or registration changes,
  verify behavior through the real caller or configured component: direct method
  calls alone do not prove that wiring works. Preserve domain-specific
  assertions and negative cases specified by the skill.
* PHPStan and Psalm Make targets serialize their shared cache and report work
  inside one PHP container. Do not run direct analyzers or other cache-clearing
  commands concurrently with them, and do not delete their lock file during a
  run. Separate containers sharing reports are not covered by this lock.
* Select checks from the complete task diff against its original baseline,
  including staged, unstaged, and new task files; exclude unrelated work. Map
  each check to changed behavior or an affected consumer before running it.
  Skill validation sections are conditional menus, not mandatory command lists:
  reading or invoking a skill does not require executing every check it
  mentions. Skip unrelated linters, analyzers, tests, and builds.
* For Symfony service wiring or package configuration changes, run
  `bin/console lint:container` and check the affected environments. Container
  linting is not a substitute for caller-boundary tests or runtime env
  resolution. Use `make lint-yaml` when configuration YAML changes.
* For PHP source or test edits, run `make phpcs`, `make ecs`, and
  `make phpinsights` after the final relevant PHP edit. Keep PHP source and test
  lines at or below 120 characters, including docblocks and string literals;
  inspect changed lines: CodeSniffer applies a soft limit and can omit lines.
  Its `phpcs.xml.dist` ruleset checks all `src/` and `tests/`, including updated
  callers; PHP Insights also enforces a style score of 100, including
  class-member order. Passing ECS, tests, PHPStan, or Psalm does not establish
  that the other style gates pass. Apply the same checks after a rebase or
  restack that changes their inputs.
* Run relevant quality checks for the changed code. For application PHP changes,
  these include `make ecs`, `make phplint`, `make phpstan`, and `make psalm`;
  tool configuration changes need their affected tool, not automatically every
  PHP analyzer or PHPUnit. Run `make lint-markdown` when Markdown files change.
  For documentation-only changes, including AI instructions and skill text,
  Markdown lint and documentation checks are sufficient through handoff and
  commit; do not run PHPUnit or PHP static analysis merely because a skill
  documents test commands. Select other checks using
  [the validation selection guide](../../doc/TESTING.md#selecting-validation).
* Run ShellCheck for every added or changed Bash/POSIX shell script, including
  root entrypoints, sourced helpers, and tests. Use the development container's
  ShellCheck for focused checks and `make lint-workflows` for CI-equivalent
  repository-wide `*.sh` coverage. Syntax checks and regression tests do not
  replace shell lint. Fish scripts require Fish-specific validation instead.
* Apply the same selection to non-Markdown work: Symfony YAML lint is for
  `config/` YAML, workflow lint is for workflows/actions and their validators,
  Compose checks are for container configuration, and script regressions are for
  affected tooling. Application tests are required for PHP behavior,
  dependency/runtime changes, or executable application configuration even
  without a changed `.php` file; they are not required for isolated lint
  configuration or unrelated developer scripts. CI's conservative [path selection](../../doc/GITHUB_WORKFLOWS.md#choosing-the-validation-path)
  keeps whole suites when selected; do not turn local focused-test advice into
  changed-file-only CI testing.
* Run checks against the final affected file contents. Run `make lint-markdown`
  whenever task Markdown is added, modified, renamed, or deleted, including
  agent profiles and skill text. Also run `make check-skills` for those changes
  and for removed/renamed link targets or checker changes. Without Markdown or
  Markdown-linter/configuration changes, skip Markdown lint; without
  documentation/checker impact, skip `check-skills`. Reuse successful results on
  unchanged inputs during the same agent's work; rerun only checks invalidated
  by later edits, not the entire checklist. Independent verification still runs
  its own scoped checks.  Inspect staged and unstaged diffs before handoff or
  commit, including first-line headings and the 80-character Markdown line
  limit.
* Markdown lint checks the whole repository. After a rebase or restack, rerun
  `make lint-markdown` on the final checkout if the task or the new base changed
  Markdown or lint inputs. Run it before handoff or an approved push, even after
  a conflict-free rebase or when affected files are outside the PR diff. A pass
  before rebasing does not cover the new checkout. Fix findings within scope and
  report out-of-scope failures as blockers.
* Before a commit, follow the change-scoped validation requirements in
  [`AGENTS.md`](../../AGENTS.md#testing-and-validation). The broader application
  suite is not mandatory for changes that do not affect application behavior.
* If a required check cannot run, identify the blocker in the handoff.

## Updating documentation [ᐞ](#table-of-contents)

<a id="updating-documentation"></a>

Reflow prose at word boundaries. `make lint-markdown` rejects a soft wrap when
the next word fits within 80 characters without violating the existing
source-width rule. Count only the label of a Markdown link for this check. Keep
the final line of a paragraph short when needed. Preserve separate paragraphs
and list items, indentation, intentional hard breaks, and rendered meaning. Do
not wrap commands, fenced code, tables, or metadata as prose.

Update existing documentation when behavior, architecture, configuration, or
contributor/deployment commands change. Keep public API metadata and CLI help
aligned with the implemented contract where affected. Before editing:

* Identify the intended audience and the canonical document for the information.
  Prefer updating that document over creating duplicate guidance, and update
  repository indexes when their inventories are affected.
* Verify commands against the Makefile, scripts, or current tool help, and
  verify referenced paths and examples against files that exist in the
  repository.
* Use existing Make targets for runnable repository-script instructions,
  including diagnostics, rather than documenting direct script commands. For
  container-routed targets, show that Make works from the repository root on the
  host or inside the PHP development container. Keep host-only targets on the
  host. If no target supports a requested use case, obtain a scope decision
  before adding a target or removing that example; do not invent an equivalent
  command. Describe implementation paths, source-only helpers and internal CI
  callers without turning them into user execution instructions. Preserve their
  actual behavior and explain Make's exit-status translation where relevant.
* Use relative links to existing Markdown files and valid heading or explicit
  anchors. Run `make check-skills` to check local links and anchors and
  `make lint-markdown` for Markdown style.
* Follow [the copy-paste instruction requirements](../../AGENTS.md#clarification-and-documentation)
  for every use case, including troubleshooting and CI reproduction. Label the
  execution environment, show setup separately from subsequent commands, and
  keep fenced command blocks directly runnable without shell prompt prefixes.
* In user-facing command tables, show complete commands such as
  `make test-make-routing`, not bare target names. Label implementation paths
  separately so users do not mistake suite filenames for execution instructions.
  State whether multiple commands are alternatives or a required sequence, and
  use a single focused command in troubleshooting examples when appropriate.
* Distinguish focused checks from aggregates by their explicit command names.
  When a table claims to cover an aggregate, verify it against the actual runner
  and include every constituent suite's supported focused command. Explain
  failures and coverage limits without implying that a focused pass verifies the
  aggregate or hosted CI.

For every task that adds, modifies, removes, or renames repository content,
inspect the [skills index](README.md) and relevant skill guidance for the affected
paths and behavior. Compare them with the complete task diff and final
implementation, including changed commands, examples, links, callers, and
validation. Update skills and their indexes or shared guidance when the change
makes them inaccurate; do not edit unrelated skills merely to record a review.
If no skill update is needed, say so at handoff. Skill consultation and loading
metadata are not additional approval gates.

Individual skills identify domain-specific documents or metadata; avoid creating
parallel guidance or duplicating fast-changing versions from manifests.

## Handoff [ᐞ](#table-of-contents)

<a id="handoff"></a>

State what changed, which files were affected, and each validation command with
its result or reason it was skipped or blocked. Distinguish checks of skill
documentation from execution of the workflow it describes; writing a recipe
skill, for example, does not imply that recipes were updated.

Summarize consequential contract decisions and the behavior boundaries actually
verified when relevant. Distinguish observed results from assumptions and
unverified behavior, including when a passing check covers only part of the
requested outcome. Report remaining blockers and evidence gaps explicitly; do
not imply that a documented procedure or a narrower check proved the complete
runtime behavior. Use the domain skill for any additional task-specific
evidence, without requiring a fixed handoff template for every skill.

For database changes, state whether a migration was generated, reviewed, or
applied to a non-production database.

Follow the [repository commit-proposal requirement](../../AGENTS.md#clarification-and-documentation)
for each logical set of file changes reported as complete, even when the larger
task continues. Before each such response and again at final handoff, inspect
Git status and the staged and unstaged diffs to identify uncommitted task
changes, including any new task files. Exclude unrelated work.

If no uncommitted task changes remain, omit the entire proposal section. A
branch can still differ from its base after a rebase, but resolutions recorded
in rewritten commits are already committed. Read-only answers and in-progress
updates do not need proposals.

Use `Type(scope): short description`. These are proposals only; follow the
[per-action approval rules](#preparing-a-change) before taking either action. Never
insert proposed commit messages into source or documentation files. Place this
section after any copyable Markdown version and follow these rules:

* Provide an individual proposal for each logical change and explicitly list the
  changed file paths it covers.
* Give each proposal a readable label and put only the complete commit message
  in its fenced code block, without shell commands or commentary.
* Combine related files changed for the same task into one logical proposal; do
  not split a cohesive change into separate proposals merely by file.
* After the individual proposals, provide one combined commit message covering
  all current uncommitted changes for the task, including earlier steps. Exclude
  unrelated pre-existing changes and update proposals as the changeset grows.
* Put every complete message in its own fenced code block for copying and
  pasting. Keep the final combined message last, with no content following it.

---

[Back to previous](README.md)

[Back to main README.md](../../README.md)
