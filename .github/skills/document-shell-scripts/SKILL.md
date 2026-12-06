---
name: document-shell-scripts
description: Apply shared script documentation rules with shell-specific header placement, sourcing, quoting and validation safeguards.
---

# What is this?

<a id="what-is-this"></a>

Use this skill for shell-specific details when documenting tracked `*.sh` files.
The [shared script conventions](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
own formatting, header sections, caller lists and code-comment rules for every
language. This adapter does not authorize executable behavior changes.

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Shell documentation conventions](#shell-documentation-conventions)
    * [Caller context](#caller-context)
    * [Workflow](#workflow)
    * [Code comments](#code-comments)
    * [Validation](#validation)

## Shell documentation conventions [ᐞ](#table-of-contents)

<a id="shell-documentation-conventions"></a>

Place the native `#` header immediately after the shebang. For a sourceable file
without a shebang, place it at the beginning. Keep the existing interpreter and
execution mode; Bash syntax must not be presented as portable `sh`.

Apply the [common header layout](../maintain-repository-scripts/SKILL.md#headers)
using a comment-only block. For example:

```bash
#!/usr/bin/env bash

#
# Check workflow metadata without executing workflow steps.
#
# Usage:
#   From the repository root on the Docker host:
#     make lint-workflows
#   For exact script-status diagnostics from the same root inside the container:
#     bash scripts/checks/lint-workflows.sh
#
```

## Caller context [ᐞ](#table-of-contents)

<a id="caller-context"></a>

Follow the [common caller-list rules](../maintain-repository-scripts/SKILL.md#caller-lists).
For shell helpers, distinguish sourcing from subprocess invocation and preserve
the caller's shell environment. A sourced integration is not a standalone CLI.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

Apply the [repository script workflow](../maintain-repository-scripts/SKILL.md#workflow)
and shared conventions. A repository-wide shell inventory includes root and
Docker entrypoints, sourced helpers and tests, not only `scripts/`:

```bash
# Repository root on the Docker host
git ls-files '*.sh'
```

For behavior changes, use [maintain-development-tooling](../maintain-development-tooling/SKILL.md).
Check quoting, expansions, argument boundaries, pipelines, subshells, traps and
failure propagation; do not normalize them as cosmetic changes.

Apply the [shared statement-separation rule](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
inside branches and loops as well as between complete blocks. Preserve heredocs,
quoted commands and continuations when adding visual separation.

## Code comments [ᐞ](#table-of-contents)

<a id="code-comments"></a>

Use the [common comment rules](../maintain-repository-scripts/SKILL.md#code-comments).
Explain subtle shell semantics where necessary. Preserve tool directives such as
`shellcheck source=` comments and whitespace inside quoted multiline strings or
heredocs.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

For comment-only work, inspect the diff for unchanged executable statements,
quoting, shebangs and modes. Do not execute the script just to check its header.
For executable changes, follow the [shell validation guidance](../maintain-development-tooling/SKILL.md#validation).
Use the [shared documentation checks](../maintain-repository-scripts/SKILL.md#tests-and-validation)
when Markdown changes. Documentation checks cannot prove a header's runtime
claims.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
