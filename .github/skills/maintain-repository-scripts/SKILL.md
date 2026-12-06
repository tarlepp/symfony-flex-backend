---
name: maintain-repository-scripts
description: Maintain repository scripts using shared formatting, header, comment and caller rules, responsibility-based placement, and focused validation.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when adding, changing or reviewing repository scripts in any
language, including helpers, entrypoints, sourced integrations, modules and
tests. It owns the shared formatting, header, comment and caller-list rules,
including scripts outside `scripts/`. Its placement rules apply to `scripts/`.

For Make routing, checker behavior and detailed readability reviews, consult
[maintain-development-tooling](../maintain-development-tooling/SKILL.md).

The [shell](../document-shell-scripts/SKILL.md) and [Python](../document-python-scripts/SKILL.md)
adapters add language-specific details to this contract. For CI behavior or
dependency pins, use the relevant workflow or dependency skill.

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Script tree and ownership](#script-tree-and-ownership)
    * [Workflow](#workflow)
    * [Shared script conventions](#shared-script-conventions)
      * [Headers](#headers)
      * [Caller lists](#caller-lists)
      * [Code comments](#code-comments)
    * [Callers and path integrity](#callers-and-path-integrity)
    * [Tests and validation](#tests-and-validation)

## Script tree and ownership [ᐞ](#table-of-contents)

<a id="script-tree-and-ownership"></a>

Use the [scripts guide](../../../scripts/README.md#directory-layout) as the current
source for group responsibilities. Existing groups include `ci/`, `checks/`,
`docker/`, `make/`, `output/`, and `reports/`. Put a script in the group that
owns its primary responsibility; extend an existing group rather than creating a
new group or leaving an ordinary script at the `scripts/` root without a clear
reason.

Keep focused regression tests in the owning group's `tests/` directory. Reserve
`scripts/tests/` for cross-group runners and shared test orchestration. When a
test exercises several groups, decide from its main responsibility whether it is
a focused group test or a cross-group runner; do not relocate it solely to make
paths shorter.

Follow the existing implementation for interpreter, naming, executable mode, and
test style. A directory move changes `__file__` and `BASH_SOURCE`-relative
paths: update root and sibling discovery deliberately, including isolated test
fixtures. Update the scripts guide when group responsibilities or test ownership
changes.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Read the scripts guide, the owning script or nearest equivalent, its focused
   tests, and relevant callers before editing. Check both direct invocation and
   indirect routes through Make, CI, Docker, actions, or another script. For a
   folder-wide review, inventory every tracked path under `scripts/` rather than
   filtering only `.sh` and `.py`. Classify documentation separately, but include
   other languages, sourced integrations, modules and tests in the review.
2. Place new scripts and tests according to the ownership rules above. Extend
   existing helpers and test mechanisms where appropriate; do not create
   parallel wrappers or a new testing framework for a localized change.
3. Preserve the script's observable contract: interpreter, sourced-versus-run
   behavior, working-directory assumptions, argument boundaries, environment,
   output streams and formats, exit statuses, side effects, and network access.
   Ask before changing a public command, destructive behavior, supported
   platform, or failure policy.
4. Update every affected caller and path consumer, including CI path filters,
   ShellCheck inputs, Make recipes, documentation, test-runner inventories, and
   fixture copies when applicable. Distinguish runtime callers from static
   references and tests that only inspect source.
5. Add or update focused tests at the owning behavior boundary. Cover relevant
   success and failure paths, missing prerequisites, and subprocess errors. Mock
   Docker, GitHub, registries, and other external commands using existing
   fixture patterns; unexpected external calls should fail.
6. Review the complete diff for stale paths, executable modes, accidental
   behavior changes, and generated artifacts. Keep unrelated work untouched.

## Shared script conventions [ᐞ](#table-of-contents)

<a id="shared-script-conventions"></a>

These are the common rules for every script language; other skills should link
here rather than restating them. Read the complete script and actual callers
before documenting its contract. Verify inputs, working directory, environment,
prerequisites, output, exit statuses, side effects and execution context.

Use `.editorconfig` and the established language convention for formatting.
Executable blocks and continuations use four spaces unless the owning format
requires otherwise; do not retain indentation copied from workflow YAML.
Separate meaningful setup, validation, execution, assertion and reporting phases
with blank lines, keeping closely related statements together. Do not introduce
a formatter, quote style or structural refactor solely to make files identical.

Apply this separation inside branches and loops as well as between top-level
steps. Leave a blank line between a command and assertions about its result,
after a completed control-flow block before the next distinct command or
assertion, and before a separate guard. For example, a test invocation, its
`grep` assertion, and a subsequent failure guard are separate steps even when
each is only one statement. Keep consecutive assertions about the same result
and assignments forming one setup together. Review whole functions and test
scenarios, not only the reported example; preserve literal and continued-command
boundaries.

Preserve interpreter declarations, language directives, source-only behavior,
observable docstrings, executable modes and literal data. Strings, regular
expressions, heredocs and fixture whitespace are not formatting targets. For
folder-wide work, record each script as changed or reviewed without action in a
session artifact; leave already-consistent files unchanged. Follow the
[complete-file review safeguards](../maintain-development-tooling/SKILL.md#script-readability-reviews)
for deeper readability analysis.

### Headers [ᐞ](#table-of-contents)

<a id="headers"></a>

Start with a concise, unlabeled purpose sentence, not `Purpose:`. Use native
comment syntax and preserve required declarations or directives. Language
adapters define placement and docstring exceptions, not separate common rules.

Separate the purpose and sections with blank comment lines. Put each section
label on its own line, including its colon, and indent content two spaces beyond
the normal comment-text position. Use only applicable sections, such as
`Usage:`, `Inputs:`, `Environment:`, `Requirements:`, `Details:`, `Effects:`,
`Exit Status:`, `Security Note:` and `Callers:`. Do not add empty sections or
force every script into an identical list of headings.

Follow the [shared command guidance](../shared-guidance.md#updating-documentation):
use existing Make targets for user-facing usage examples. Describe internal
invocation contracts separately from those examples. Identify the working
directory and host/container context. List meaningful modes as separate commands
and preserve argument boundaries. Do not present an import-only or source-only
helper as a standalone executable.

Keep headers factual and specific. Describe non-obvious defaults, limitations
and safety boundaries without repeating the implementation or copying a manual.
Do not execute mutation, upload or lifecycle operations merely to verify their
documentation.

### Caller lists [ᐞ](#table-of-contents)

<a id="caller-lists"></a>

Include `Callers:` when repository integration adds useful context. Group
callers under applicable categories such as `Makefile:`, `GitHub Actions:`,
`Docker:` or `Scripts:`. Put each named target, workflow, action, script or other
caller in its own list item. Do not combine caller names with commas, "and", or
brace shorthand. Wrapped descriptions must refer to that one caller; inspect
continuation lines as well as the first line of each item.

Use exact target names and full repository-relative paths. Verify direct
invocation, sourcing and relevant Make/workflow chains from current files.
Explain relations such as "sources" or "via Make" when not apparent. Static file
lists, path filters, documentation and source-inspection tests are not runtime
callers. Omit the section when no useful caller exists rather than guessing.
Document a shared macro or dispatcher as its own caller instead of enumerating
all transitive consumers of a generic helper.

### Code comments [ᐞ](#table-of-contents)

<a id="code-comments"></a>

Explain non-obvious intent, language semantics, safety constraints or meaningful
phase boundaries, not obvious statements. Keep comments next to the code they
clarify and update or remove stale explanations. Describe only behavior proven
by the implementation and callers; do not promise safety, cleanup, portability
or read-only operation without evidence. Do not add comments merely to increase
coverage or turn documentation work into a refactor.

## Callers and path integrity [ᐞ](#table-of-contents)

<a id="callers-and-path-integrity"></a>

Trace references from the implementation outward. Depending on the script,
inspect:

* `Makefile` and `scripts/make/` for Make dispatch, recipes, and shell
  integration.
* `.github/workflows/` and `.github/actions/` for job invocations, path filters,
  cache keys, and embedded shell consumers.
* `Dockerfile`, `docker/`, and `.devcontainer/` for entrypoints and sourced
  integrations.
* The owning group's `tests/`, `scripts/tests/` cross-group runners, and
  `scripts/README.md` for test discovery and documented commands.

For paths derived from a script's own location, verify the expected repository
root and sibling paths after the move. For path-sensitive fixtures, reproduce
the new directory layout rather than placing files at the old flat paths. Search
for old references after updates and inspect each match; avoid blind global
replacements that can alter unrelated names or behavior.

Follow the workflow skill when extracting shell logic into named scripts. Keep
simple callers in YAML and put pipelines, command sequences and conditionals in
their owning Bash script. Repository scripts require checkout first. Update
isolated fixtures that copy the original helpers so they also contain the new
entrypoint, and exercise the real YAML command rather than a copied version of
its old inline body.

When script behavior is part of Make, workflow, or container execution, use
[maintain-development-tooling](../maintain-development-tooling/SKILL.md) and, as
applicable, [update-github-workflows](../update-github-workflows/SKILL.md) or [update-docker-environment](../update-docker-environment/SKILL.md).
For shell documentation only, use [document-shell-scripts](../document-shell-scripts/SKILL.md).
For Python documentation only, use [document-python-scripts](../document-python-scripts/SKILL.md).

## Tests and validation [ᐞ](#tests-and-validation)

<a id="tests-and-validation"></a>

Select validation for changed behavior, not only changed file extensions. Follow
the [testing guide](../../../doc/TESTING.md#selecting-validation) and the validation
section of [maintain-development-tooling](../maintain-development-tooling/SKILL.md#validation)
for the exact affected targets and execution boundaries.

From the repository root on the Docker host with the PHP development service
running, documentation-only changes require:

```bash
make lint-markdown
make check-skills
```

For executable Bash or Python changes, follow the tooling skill's syntax check
for each exact changed path inside the PHP development container. Run the
focused suite and any affected aggregate or CI entry point when relevant. All
Bash/POSIX shell scripts, including helpers and tests, require ShellCheck;
`make lint-workflows` covers repository `*.sh` files in local and CI checks. Python
scripts, regression tests, and runners also require the tooling skill's
[Python type check](../maintain-development-tooling/SKILL.md#validation); compilation
and passing runtime tests are not substitutes.

Do not treat Bash and Python checks as coverage for other script languages.
Inside the PHP development container, check changed PHP scripts with `php -l`,
CommonJS files with `node --check`, and Fish scripts with `fish --no-execute`. Use
the existing nvm environment when Node is not on the noninteractive PATH; do not
install another tool or fall back to host execution. Run the affected existing
regression or read-only caller as appropriate. For comments/formatting work,
compare executable tokens or syntax trees where available and preserve all
literal data; syntax checks alone do not prove behavior equivalence.

Documentation checks and offline mocks do not prove that a live workflow or
external service ran.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
