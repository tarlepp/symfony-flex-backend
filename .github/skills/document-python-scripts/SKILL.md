---
name: document-python-scripts
description: Apply shared script documentation rules with Python-specific docstring, import, runner and syntax-tree safeguards.
---

# What is this?

<a id="what-is-this"></a>

Use this skill for Python-specific details when documenting tracked `*.py`
files. The [shared script conventions](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
own formatting, header sections, caller lists and code-comment rules for every
language. This adapter does not authorize executable behavior changes.

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Python documentation conventions](#python-documentation-conventions)
    * [Caller context](#caller-context)
    * [Workflow](#workflow)
    * [Function documentation and code comments](#function-documentation-and-code-comments)
    * [Validation](#validation)

## Python documentation conventions [ᐞ](#table-of-contents)

<a id="python-documentation-conventions"></a>

Place a triple-quoted purpose docstring after the shebang and encoding
declaration, before imports including `__future__`. Follow it with a blank line
and a `#` comment header for detailed maintainer documentation, using the
[common header layout](../maintain-repository-scripts/SKILL.md#headers).

Preserve existing docstrings exactly when they supply CLI help or another
observable output, even if they contain more than a purpose sentence. Do not
change the help implementation to normalize documentation. For non-observable
docstrings, detailed sections can move into comments while the purpose remains.

```python
#!/usr/bin/env python3
"""Validate skill metadata and repository documentation links."""

#
# Usage:
#   From the repository root on the Docker host:
#     make check-skills
#   For exact checker-status diagnostics from the same root inside the container:
#     python3 scripts/checks/check-skills.py
```

Retain the established import and continuation style. Distinguish direct
execution, imports and runner-loaded tests, including any import-time effects.

## Caller context [ᐞ](#table-of-contents)

<a id="caller-context"></a>

Follow the [common caller-list rules](../maintain-repository-scripts/SKILL.md#caller-lists).
For runner-loaded tests, verify module loading and supplied arguments. For
example, [the workflow test runner](../../../scripts/tests/run-workflow-tests.py)
loads a test module and passes additional arguments through `sys.argv` before
running `unittest`.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

Apply the [repository script workflow](../maintain-repository-scripts/SKILL.md#workflow)
and shared conventions. A repository-wide Python inventory includes modules,
tests and runners:

```bash
# Repository root on the Docker host
git ls-files '*.py'
```

Review complete function bodies as well as file headers, applying the
[shared statement-separation rule](../maintain-repository-scripts/SKILL.md#shared-script-conventions)
inside branches and test scenarios without changing multiline strings. Follow the
[tooling skill](../maintain-development-tooling/SKILL.md) for behavior changes.

Do not import a module merely to review documentation; imports may have effects.

## Function documentation and code comments [ᐞ](#table-of-contents)

<a id="function-documentation-and-code-comments"></a>

Use the [common comment rules](../maintain-repository-scripts/SKILL.md#code-comments).
A short function docstring can explain assumptions, returns, failures or effects
not conveyed by its name and signature. Leave self-explanatory helpers alone.
Use a preceding comment instead when changing `__doc__` would alter an
observable contract. Preserve multiline string and fixture data.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

For comment/docstring work, verify unchanged executable statements, import
order, declarations and modes, including observable `__doc__` values. Compare
ASTs and literal data for formatting-only executable edits. For executable
changes, follow the [Python validation guidance](../maintain-development-tooling/SKILL.md#validation).
Use the [shared documentation checks](../maintain-repository-scripts/SKILL.md#tests-and-validation)
when Markdown changes. Documentation checks cannot prove a module's runtime
claims.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
