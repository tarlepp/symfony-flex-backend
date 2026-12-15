# What is this?

<a id="what-is-this"></a>

Detailed review guidance for the [development tooling skill](SKILL.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Script readability reviews](#script-readability-reviews)
      * [Makefile and fragment readability reviews](#makefile-and-fragment-readability-reviews)
      * [Shell review checks](#shell-readability-reviews)
      * [Python review checks](#python-readability-reviews)

## Script readability reviews [ᐞ](#table-of-contents)

<a id="script-readability-reviews"></a>

For repository-wide reviews, inventory tracked files for the requested language
from the repository root on the Docker host. For a review of `scripts/`, include
the whole folder inventory, not only Bash and Python:

```bash
git ls-files 'Makefile' '**/Makefile' '*.mk'
git ls-files '*.sh'
git ls-files '*.py'
git ls-files 'scripts/*'
```

Classify documentation separately and review every script language found. For
Make sources, use the [Makefile-specific readability checks](#makefile-and-fragment-readability-reviews).
For scripts, apply the [shared script conventions](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
and [interpreter-specific validation](../maintain-repository-scripts/SKILL.md#tests-and-validation)
rather than claiming Bash/Python checks cover the entire folder.

Read every inventoried file, including entrypoints, helpers, runners, and
regression fixtures. Inspect actual callers in Make, CI, Docker, and other
scripts as relevant. Do not execute or import a script merely to review it:
entrypoints, imports, and tests can have side effects.

Review the entire file against that contract, not only its header or the first
example reported. Include tests and sourced helpers. Passing syntax, ShellCheck
or Ruff correctness checks alone does not establish readability or documentation
consistency.

Return a backlog grouped by exact file path. For each file, give concrete
observations with function names or line references, proposed improvements,
priority, status, and the affected validation boundary. Mark files with no
justified change as reviewed with no action; do not manufacture a refactor to
fill the inventory. Separate readability work from correctness findings and
intentional behavior changes. A review request alone does not authorize
implementing the backlog or changing command contracts.

Use this readability rubric when assessing each finding:

* **Scanability:** Can a maintainer quickly see the script's phases, branching,
  and validation/execution/reporting order?
* **Names and state:** Do names explain intent, and are variable scope, state
  changes, side effects, and outcome codes easy to follow?
* **Commands and data flow:** Are quoting, optional arguments, pipelines,
  subprocesses, and input/output boundaries legible without hiding behavior?
* **Abstraction and explanation:** Do functions and comments clarify meaningful
  units and non-obvious behavior without fragmenting simple flows or restating
  syntax?

Label each proposed improvement as a **quick win** when it is a localized
readability change that preserves the script's structure, or **structural** when
it requires materially reorganizing control flow, state, or helper boundaries.
Give the reason and a concrete improvement for each label; keep priority and
validation separate. Report correctness or safety issues as such, not as
readability findings. Prefer actionable, behavior-preserving proposals and do
not treat shorter source or mechanical reformatting as improvement by itself.

Assess these concerns against the actual code:

* Treat human readability as a primary acceptance criterion, not merely fewer
  lines or extracted functions. Use blank lines to separate logical steps across
  all statement types, including setup, computations, calls, control flow, and
  validation, execution, and reporting. Keep closely related statements together
  when they form one step; do not insert blank lines mechanically between every
  statement. Review the final source for visual breathing room and behavior preservation.
* For a whitespace-focused review, inspect complete function bodies and test
  scenarios for crowded transitions, considering each boundary rather than
  matching only specific statement pairs. Separate a setup or computation from a
  distinct subsequent action, even when the previous statement spans multiple
  lines or the next immediately uses its value. For example, `status = 0` and a
  following `for` loop need an empty line between them. Also inspect transitions
  before and after control-flow blocks and between test setup, execution, and
  assertions, including transitions inside each branch. A command followed by a
  `grep` assertion needs separation; so do a closing `fi` followed by a distinct
  assertion and an assertion followed by a separate failure guard. Apply the
  [shared separation rule](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
  across the complete inventory, not just the cited loop. Keep related
  assignments or calls together when they form one logical step. Record precise
  locations and the intended separation in the review backlog, even when no
  structural refactor is needed. Mark already readable files as reviewed without
  action.
* Blank lines in shell heredocs, quoted strings, and Python multiline strings
  are data, not visual spacing. Do not insert lines there or inside continued
  shell commands, pipelines, or Python expressions without verifying their
  semantics. Preserve fixture output, indentation, and surrounding control flow;
  review whitespace-only diffs against the original executable content rather
  than assuming all whitespace is harmless.
* Prefer descriptive names, explicit phases, readable multiline commands, and
  focused functions for substantial parsing, validation, execution, or reporting
  blocks. Keep short linear wrappers simple; do not extract every command,
  impose arbitrary function/file limits, or split scripts by size alone.
* Remove repeated algorithms through the closest existing owner. Extract a
  helper only when it has a clear responsibility and reduces cognitive load;
  avoid extra files or generic dispatch frameworks for single-use logic.
* Make state and data flow visible: keep state local where possible, identify
  intentional shared state and side effects, and name internal outcome codes.
  Explain non-obvious delimiters and regexes. Replace misleading comments and
  redundant steps rather than narrating each operation.
* Preserve interpreter, working-directory assumptions, argument boundaries,
  failure propagation, signals, cleanup, output streams, color controls, and
  machine-readable data.
* Keep test setup, action, and assertions distinguishable. Use named scenarios
  and reusable fixture builders where they remove repetition; unexpected mock
  calls must still fail. Preserve coverage and failure diagnostics, including
  partial lines, TTY behavior, and interrupted commands where relevant.

Implement approved items in bounded changesets, preserving the
[shared branch and publication rules](../shared-guidance.md#preparing-a-change).
Establish focused behavior coverage before restructuring a complex script.
Documentation checks alone do not prove script behavior or live CI execution.
Follow the skill's [validation guidance](SKILL.md#validation).

### Makefile and fragment readability reviews [ᐞ](#table-of-contents)

<a id="makefile-and-fragment-readability-reviews"></a>

Review the top-level `Makefile` and every tracked `*.mk` file in scope, including
the target fragments under `scripts/make/targets/`. Treat them as Make source,
not as shell scripts: `.editorconfig` uses tabs for the top-level `Makefile`,
while fragment formatting uses the default four-space indentation. Every recipe
line must begin with a tab.

Use the same readability goals as script reviews, adapted to Make semantics:

* Separate configuration, registration, dispatch, helper definitions and target
  recipes into visible phases. Within recipes, use blank lines between distinct
  setup, validation, execution and reporting steps, but keep related commands
  together.
* Use descriptive variable and target names, and comments for non-obvious Make
  expansion, routing or phase behavior. Do not add a comment or abstraction for
  syntax that is already clear.
* Split dense shell recipes and long Make expressions into readable
  continuations. Preserve tabbed recipe starts, continuations, dollar escaping,
  quoting, argument boundaries, and the intended single-shell scope. Do not insert
  blank lines inside continued commands without checking Make/shell semantics.
* Keep each `REGISTER_TARGET` declaration in the registry phase and its recipe
  with `##` help description in the recipes phase of the same fragment. Preserve
  two-pass fragment loading, registration and help order, `.PHONY` behavior,
  host/wrapped/direct routing, mixed goals, dry runs, environment forwarding,
  and output contracts.
* Avoid mechanical line wrapping, cosmetic churn, or splitting simple commands.
  Leave already readable targets and fragments unchanged. Record reviewed files
  with no justified action rather than manufacturing edits.

For review backlogs, group observations by exact file and identify priority,
quick-win or structural scope, status, and the relevant Make behavior boundary.
Keep correctness findings separate from readability proposals. A review does not
authorize implementation or changes to target behavior.

### Shell review checks [ᐞ](#table-of-contents)

<a id="shell-readability-reviews"></a>

Include root entrypoints, `docker/` scripts, and sourced integrations. Preserve
sourced-versus-executed behavior, pipeline and subshell statuses, and traps. Use
argument arrays where they clarify quoting and optional flags. Explain
non-obvious embedded awk or jq. Do not add blanket `set -euo pipefail` to
sourced helpers or status-collecting wrappers; Bash conditional execution can
also disable `errexit` in functions.

### Python review checks [ᐞ](#table-of-contents)

<a id="python-readability-reviews"></a>

Trace direct execution, imports, and runner-loaded tests. Preserve import-time
behavior, exception handling, subprocess arguments and status handling, and
fixture cleanup. Check that fixture paths and mocks still match real callers.
Narrow optional values before use, including regex matches before `.group()`.
Use an explicit guard or assertion that Pyright can recognize; do not suppress
the diagnostic or assume a passing fixture proves the value cannot be `None`.
Use [document-python-scripts](../document-python-scripts/SKILL.md) for headers,
function contracts, and explanatory comments.

---

[Back to development tooling skill](SKILL.md)
