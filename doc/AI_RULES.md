# What is this?

<a id="what-is-this"></a>

`AI_RULES.md` explains how to maintain this repository's AI guidance and how to
turn recurring, machine-detectable mistakes into existing tests or CI checks. It
does not restate day-to-day coding instructions.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Purpose and scope](#purpose-and-scope)
    * [Guidance roles and precedence](#guidance-roles-and-precedence)
    * [Documentation ownership](#documentation-ownership)
    * [Maintaining task-specific skills](#maintaining-task-specific-skills)
    * [Enforcement model](#enforcement-model)
    * [Current CI alignment](#current-ci-alignment)
    * [Maintenance workflow](#maintenance-workflow)
    * [Turning recurring mistakes into checks](#turning-recurring-mistakes-into-checks)
    * [Writing effective rules](#writing-effective-rules)
    * [Further improvements](#further-improvements)
    * [Related files](#related-files)

## Purpose and scope [ᐞ](#table-of-contents)

<a id="purpose-and-scope"></a>

The actionable repository-wide requirements are in [`AGENTS.md`](../AGENTS.md).
This document has a narrower role: keep the AI documentation system
maintainable, and guide decisions about whether recurring review feedback should
become a documented rule, a task-specific skill, or an automated check.

The canonical AI documentation inventory and reading order is in the [README](../README.md#ai-assisted-development).
Keep that inventory current when AI guidance files are added, removed, or
renamed.

## Guidance roles and precedence [ᐞ](#table-of-contents)

<a id="guidance-roles-and-precedence"></a>

Use the following precedence when instructions conflict:

1. System, platform, and tool instructions.
2. Repository-wide actionable requirements in [`AGENTS.md`](../AGENTS.md).
   [Copilot instructions](../.github/copilot-instructions.md) direct Copilot to
   that source rather than maintaining a second policy list.
3. Matching task-specific workflows in the [skills index](../.github/skills/README.md),
   which supplement repository-wide instructions.
4. Existing implementation, configuration, tests, lint rules, and CI as the
   source of truth for current behavior.

[`CLAUDE.md`](../CLAUDE.md) provides project architecture and workflow context.
The [pull request template](../.github/pull_request_template.md) is a review checklist,
not an instruction hierarchy layer.

The [project agent profiles](FEATURE_AGENTS.md) define feature-delivery roles, approval
gates, and specialist handoffs. They supplement repository instructions and
skills, not override them. Keep their routing, tool access, and client
limitations aligned when changing the workflow; only the feature lead is
user-facing. The implementer may delegate bounded, explicitly authorized rebase
conflict work to the hidden conflict resolver while paused, or approved bounded
CVE work to the hidden CVE fixer. Both workers return to that implementer
without delegation or publication; independent verification and approval gates
remain unchanged. The [CVE routing contract](FEATURE_AGENTS.md#cve-remediation)
preserves original scanner evidence and cumulative repair limits.

When documentation conflicts with actual behavior, resolve the drift by updating
the inaccurate guidance or the implementation as appropriate; do not preserve a
rule that the project no longer follows.

## Documentation ownership [ᐞ](#table-of-contents)

<a id="documentation-ownership"></a>

Use the owner for the topic being changed; other pages can summarize and link to
it for their audience. Ownership is not a new precedence rule or permission to
change an agent contract. Source code, configuration, tests, and CI remain the
evidence for current behavior; resolve any drift instead of assuming a document
describes the implementation accurately.

| Topic | Primary owner | Supporting references |
| --- | --- | --- |
| AI documentation inventory and reading order | [README](../README.md#ai-assisted-development) | [Documentation index](README.md) |
| Repository-wide agent requirements | [AGENTS.md](../AGENTS.md) | [Copilot entry point](../.github/copilot-instructions.md), [CLAUDE.md](../CLAUDE.md) for context |
| Common skill preparation, validation, and handoff | [Shared guidance](../.github/skills/shared-guidance.md) | `AGENTS.md` for repository-wide requirements |
| Skill selection, inventory, and format | [Skills index](../.github/skills/README.md) | [Visual introduction](AI_AGENTS_AND_SKILLS.md) for common starting points |
| Task-specific workflows and safeguards | The relevant skill in the [skills index](../.github/skills/README.md) | Implementation, callers, tests, and configuration |
| Feature-agent roles, routing, and handoffs | [Feature-agent reference and linked profiles](FEATURE_AGENTS.md#agents-and-routing) together | [Visual introduction](AI_AGENTS_AND_SKILLS.md) for an overview; actual client capabilities must be verified |
| Agent IDE setup and tool diagnostics | [Client setup reference](AI_AGENT_CLIENT_SETUP.md) | [Feature-agent reference](FEATURE_AGENTS.md#compatibility-and-limitations) for workflow limitations and evidence |
| AI guidance maintenance and enforcement decisions | This document | [maintain-ai-guidance skill](../.github/skills/maintain-ai-guidance/SKILL.md) for the workflow |
| CI execution and merge policy | Workflow files, including [core CI](../.github/workflows/main.yml), for execution; [required checks](REQUIRED_CHECKS.md) for merge policy | [CI guide](GITHUB_WORKFLOWS.md) for explanation and troubleshooting |

When a change crosses topics, update each affected owner and check its
summaries, links, and consumers. Keep approval gates, role permissions, and
other established contracts consistent; clarifying ownership alone does not
authorize changing them.

## Maintaining task-specific skills [ᐞ](#table-of-contents)

<a id="maintaining-task-specific-skills"></a>

Use the [skills index](../.github/skills/README.md) for the skill format, cross-linking,
shared-guidance boundaries, and skill inventory requirements. Keep common
execution and handoff instructions in [shared guidance](../.github/skills/shared-guidance.md);
write domain workflows and safeguards in their specific skills.

For changes to instructions, agent profiles, or skill contracts, use
[maintain-ai-guidance](../.github/skills/maintain-ai-guidance/SKILL.md) for inspection
targets, routing safeguards, and static versus live-client validation
boundaries.

Add a skill or expand shared policy only when a recurring need justifies it.
Before creating a new document, check whether the workflow belongs in an
existing skill or the shared guidance. New skills should cover a distinct
workflow rather than repeat repository-wide instructions or overlap an existing
skill.

## Enforcement model [ᐞ](#table-of-contents)

<a id="enforcement-model"></a>

Prefer concise instructions for expectations that require judgment, such as
scope control and following the closest existing pattern. For reliably
machine-detectable requirements, first use or extend the project tooling that
already owns that behavior.

Existing enforcement includes:

* ECS and PHP_CodeSniffer for coding style,
* PHPStan and Psalm for static analysis,
* PHPUnit for behavior,
* Doctrine schema validation for mapping consistency,
* configuration and Markdown linting, and
* CI jobs for dependency, secret, container-image, and build checks.

Do not add a parallel check when an existing tool or CI job can cover the
requirement clearly.

## Current CI alignment [ᐞ](#table-of-contents)

<a id="current-ci-alignment"></a>

Use [core CI](../.github/workflows/main.yml) and the other workflow files as the
source of truth for events, jobs, commands, conditions, and failure behavior.
When changing CI, inspect its callers and checks rather than relying on a
summary. Keep relevant guidance aligned with the actual workflow.

The [CI guide](GITHUB_WORKFLOWS.md) explains events, job dependencies, path
selection, maintenance workflows, and troubleshooting. The [required-check
guide](REQUIRED_CHECKS.md) owns merge gates and branch-protection guidance.
Local focused checks do not change CI's path selection or prove that
GitHub-hosted checks ran.

For AI guidance changes, select validation using the [testing guide](TESTING.md#selecting-validation)
and distinguish these types of evidence:

* **Static checks:** `make lint-markdown` checks Markdown style. `make check-skills`
  checks skill metadata, index coverage, and local Markdown links and anchors;
  it does not validate agent front matter or fetch external links.
* **Manual contract review:** Inspect the complete diff, affected profiles and
  their callers for consistent role boundaries, approvals, and handoffs. Review
  profile fields and tool identifiers against the intended client's current
  documentation. This review does not prove the client enforces them.
* **Live-client verification:** When discovery, permissions, or routing changes,
  exercise the affected path in the intended client as described by the
  [maintenance skill](../.github/skills/maintain-ai-guidance/SKILL.md#validation).
  Obtain any required authorization first. If a client or authorized scenario is
  unavailable, report the affected behavior as unverified, not passed.

Report the three results separately. Passing documentation checks does not prove
agent discovery, permissions, approval enforcement, or delegation.

For local CI reproduction and its limitations, see [AGENTS.md](../AGENTS.md#testing-and-validation)
and the [CI reproduction guide](GITHUB_WORKFLOWS.md#reproducing-checks-locally).
The workflow files remain authoritative if explanatory documentation drifts.

## Maintenance workflow [ᐞ](#table-of-contents)

<a id="maintenance-workflow"></a>

When AI-assisted work produces recurring review feedback:

1. Confirm that the correction reflects current project behavior and is not a
   one-off.
2. Decide where it belongs: repository-wide instructions, an existing or focused
   skill, shared guidance, a human review checklist, or an automated check.
   Prefer extending the closest existing source over creating overlapping
   guidance.
3. Add the rule at the narrowest appropriate location and link to an existing
   source instead of copying policy into several files.
4. If the rule is machine-detectable, prefer extending existing tooling or CI.
5. Remove obsolete or redundant guidance when conventions change.

## Turning recurring mistakes into checks [ᐞ](#table-of-contents)

<a id="turning-recurring-mistakes-into-checks"></a>

For a repeated, machine-detectable mistake, document the expected behavior in
the relevant instructions or skill, then assess whether a test, linter, or CI
check can prevent its recurrence. Keep enforcement near the code or tool that
owns the behavior, and extend an existing job in [`.github/workflows/main.yml`](../.github/workflows/main.yml)
unless a distinct lifecycle justifies a separate workflow.

Before adding a check, confirm that it is:

* specific to a recurring problem,
* understandable from its failure output,
* aligned with current architecture, and
* unlikely to create noisy false positives.

Examples of potential checks include strict-type declarations, migrations when
entity mappings change, DTO use at API boundaries, and behavior tests for new
application logic. Treat these as candidates, not unconditional requirements:
inspect existing rules and tests before introducing enforcement.

## Writing effective rules [ᐞ](#table-of-contents)

<a id="writing-effective-rules"></a>

Prefer concrete, verifiable rules tied to a repository path or behavior:

* New repositories belong in `src/Repository/` and follow `BaseRepository`
  conventions.
* New API input is validated through the established DTO and Validator flow.
* Changes to externally observable behavior include tests at the appropriate
  caller boundary.

Avoid generic directions such as “follow best practices” or “write clean code.”
Do not repeat a check already enforced by tooling unless the rule explains a
distinct behavior the tool cannot verify.

## Further improvements [ᐞ](#table-of-contents)

<a id="further-improvements"></a>

Review recurring feedback periodically, tighten CI only for well-understood
failure patterns, and prune rules that duplicate other guidance or automated
checks.

## Related files [ᐞ](#table-of-contents)

<a id="related-files"></a>

* [README](../README.md#ai-assisted-development) - canonical AI guidance inventory
* [AGENTS.md](../AGENTS.md) - actionable repository-wide instructions
* [CLAUDE.md](../CLAUDE.md) - project architecture and workflow context
* [Copilot instructions](../.github/copilot-instructions.md) - Copilot entry point
* [Skills index](../.github/skills/README.md) - task-specific workflows
* [Shared skill guidance](../.github/skills/shared-guidance.md) - common skill workflow
* [Pull request template](../.github/pull_request_template.md) - review checklist
* [Main CI workflow](../.github/workflows/main.yml) - actual CI behavior

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
