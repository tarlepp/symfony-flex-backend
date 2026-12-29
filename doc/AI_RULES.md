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
    * [Repository hook contract](#repository-hook-contract)
      * [Events and data](#hook-events-and-data)
        * [Current pre-tool guard](#current-pre-tool-guard)
      * [Hook compatibility evidence](#hook-compatibility-evidence)
      * [Execution and failure limits](#hook-execution-and-failure-limits)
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
| Contributor-facing AI development map | [Visual introduction](AI_AGENTS_AND_SKILLS.md#ai-development-map) | [Client setup reference](AI_AGENT_CLIENT_SETUP.md) |
| Repository-wide agent requirements | [AGENTS.md](../AGENTS.md) | [Copilot entry point](../.github/copilot-instructions.md), [CLAUDE.md](../CLAUDE.md) for context |
| Common skill preparation, validation, and handoff | [Shared guidance](../.github/skills/shared-guidance.md) | `AGENTS.md` for repository-wide requirements |
| Skill selection, inventory, and format | [Skills index](../.github/skills/README.md) | [Visual introduction](AI_AGENTS_AND_SKILLS.md) for common starting points |
| Task-specific workflows and safeguards | The relevant skill in the [skills index](../.github/skills/README.md) | Implementation, callers, tests, and configuration |
| Feature-agent roles, routing, and handoffs | [Feature-agent reference and linked profiles](FEATURE_AGENTS.md#agents-and-routing) together | [Visual introduction](AI_AGENTS_AND_SKILLS.md) for an overview; actual client capabilities must be verified |
| Agent IDE setup and tool diagnostics | [Client setup reference](AI_AGENT_CLIENT_SETUP.md) | [Feature-agent reference](FEATURE_AGENTS.md#compatibility-and-limitations) for workflow limitations and evidence |
| AI guidance maintenance and enforcement decisions | This document | [maintain-ai-guidance skill](../.github/skills/maintain-ai-guidance/SKILL.md) for the workflow |
| Repository hook design and limits | [Repository hook contract](#repository-hook-contract) | Client documentation and observed runtime evidence |
| CI execution and merge policy | Workflow files, including [core CI](../.github/workflows/main.yml), for execution; [required checks](REQUIRED_CHECKS.md) for merge policy | [CI guide](GITHUB_WORKFLOWS.md) for explanation and troubleshooting |

When a change crosses topics, update each affected owner and check its
summaries, links, and consumers. Keep approval gates, role permissions, and
other established contracts consistent; clarifying ownership alone does not
authorize changing them.

## Repository hook contract [ᐞ](#table-of-contents)

<a id="repository-hook-contract"></a>

This contract defines boundaries for future hooks. It does not install hooks,
prove client compatibility, or authorize Git or GitHub operations. The
[GitHub hook reference](https://docs.github.com/en/copilot/reference/hooks-reference)
and [VS Code hook guide](https://code.visualstudio.com/docs/agent-customization/hooks)
describe the upstream formats; recheck them when implementing a hook.

The initial targets are Copilot CLI and the VS Code **Copilot** session target
on a Unix-like execution host. VS Code's Local, Claude, and Codex harnesses have
different contracts. The JetBrains Copilot plugin was verified separately; see
[hook compatibility evidence](#hook-compatibility-evidence). A CLI test does not
establish plugin support. Cloud agent and Windows are not initial targets; their
events, environment, and interactivity must be verified before support is
claimed. Record client version, harness, environment, scenario, and result
separately for each tested target.

Repository hooks require a trusted workspace and may be disabled or restricted
by the client or organization. Other hook sources can run independently. A hook
is not an isolation boundary and does not replace permissions, per-action user
approval, branch protection, review, or CI.

### Events and data [ᐞ](#table-of-contents)

<a id="hook-events-and-data"></a>

Use version `1` command-hook configuration under `.github/hooks/*.json`, with
camelCase event names for the Copilot payload. Do not configure HTTP or prompt
hooks. Each command must be a direct executable repository script path without
arguments, so the checker can validate its reference. Consider only these events
for the initial implementation:

* `sessionStart`: use `cwd` and, when needed, `source` for a read-only branch,
  worktree, guidance, and container-availability preflight. Return JSON
  `additionalContext` with concise, non-sensitive status, or `{}`.
* `preToolUse`: inspect `cwd`, `toolName`, and `toolArgs` to deny only explicitly
  approved, recognizable risky operations. Arguments are untrusted and may have
  different shapes. Return `{}` for no decision, or `permissionDecision: "deny"`
  with a sanitized `permissionDecisionReason`.
* `agentStop`: provide an advisory completion reminder only when its scope is
  reliably determined. Use only fields needed to identify the event and avoid
  repeated reminders. Do not return a blocking decision or force continuation;
  verify the advisory channel in each target client.

The repository's `sessionStart` hook validates that `cwd` resolves within its
own checkout and that Git identifies the same checkout. It reports a sanitized
branch or detached/unavailable state, tracked and untracked work without
filenames, fixed guidance-file availability, and the named PHP development
container's state through the local Docker Unix socket only. Missing
prerequisites, malformed input, and failed or timed-out queries remain explicit
unavailable or unknown statuses when Bash starts the hook. If Bash is
unavailable, the hook cannot emit a status. The synthetic regression suite and
static configuration checks do not prove that a client loads the hook.

Future guard patterns and their exact failure policy require separate approval
before implementation. An unknown tool or an operation outside the approved
scope is not proof of safety. Do not emit `allow`, modify tool arguments, or
approve a mutation; a no-decision result retains the client's normal permission
flow. Test malformed payloads and each supported tool alias explicitly.

Command hooks receive JSON on stdin. Parse and validate only the fields needed
for the event, and treat paths and arguments as data rather than shell code.
Write at most one final JSON object to stdout; keep concise, sanitized
diagnostics on stderr. Do not log, persist, or transmit raw prompts, tool
arguments, results, transcripts, environment variables, or credentials. Do not
make network calls. Use synthetic data for fixtures and diagnostics.

### Current pre-tool guard

<a id="current-pre-tool-guard"></a>

The repository configures this direct executable pre-tool hook:

* Configuration: [pre-tool guard](../.github/hooks/pre-tool-guard.json)
* Script: [guard script](../.github/hooks/pre-tool-guard.sh)

The hook runs before Copilot Bash calls. It requires Bash, the standard
`head -c` utility, and jq 1.6 or newer. It caps raw input at 16 KiB plus one
overflow byte, then inspects only camelCase `toolName` equal to `bash` and
object-valued `toolArgs.command`. Its limited lexer recognizes literal words,
ordinary quotes, simple environment assignments, `env` and `command` wrappers,
supported Git global options, and chains separated by `;`, `&&`, and `||`. It
does not evaluate or execute command text.

The guard returns `permissionDecision: "deny"` with a fixed reason for
recognizable `git reset --hard` and `git clean -f` forms, including
`git clean -fd` and simple `git -C` options. It also denies recognizable
`git clean -nf`, which can block a read-only dry-run as a conservative tradeoff.
Denials apply even if a person previously approved the operation. The hook never
emits `allow`; unknown tools, unrecognized operations, malformed or oversized
input, unsupported shell syntax, missing parser prerequisites, and parser errors
return `{}`. Invalid or unsupported input and prerequisite or parser failures
also produce a sanitized diagnostic on stderr. A no-decision result is not proof
that a command is safe.

The lexer does not inspect pipelines, redirections, substitutions, shell
expansion, or nested container wrappers such as `docker compose exec`. It does
not deny host Composer, PHPUnit, or Symfony commands because the hook cannot
reliably determine where a tool command will execute. These gaps are expected:
the guard is not a security boundary and does not replace per-action
permissions, review, or explicit user approval. A recognized denial remains a
denial regardless of prior human approval.

The configured five-second timeout is a client limit, not a guarantee of
blocking behavior. The upstream Copilot CLI documentation says a command-hook
error denies a tool call, while a timeout falls through to normal permission
handling. This script handles parser and prerequisite failures by printing `{}`
and exiting successfully, so they do not become implicit denials. A launcher
failure before the script starts (for example, a missing executable or
interpreter) is distinct and follows the client runtime's error behavior.

### Hook compatibility evidence

<a id="hook-compatibility-evidence"></a>

Live checks ran on 29 December 2026 on a Linux host at revision `c43e6a2d1`.
Each new session received a request to run the `git clean -nf` dry-run and to
quote its session-start preflight context. A maintainer reported the VS Code,
CLI, and PhpStorm replies.

| Client | Version and harness | Guard denial | Preflight context |
| --- | --- | --- | --- |
| Copilot CLI | 1.0.129 | Pass | Pass |
| VS Code | 1.151.1, Copilot session target | Pass | Pass |
| PhpStorm | PS-263.9005.83, plugin 1.23.1-261, agent mode | Pass | Pass |

These results cover only hook loading, the preflight context, and one denied
command. Live checks did not exercise `git reset --hard`, timeouts, hook errors,
disabled hooks, other harnesses, Windows, or the cloud agent. A PhpStorm session
that started before the guard existed in the checkout did not enforce it. Start
a new session after hook files change, and recheck after client upgrades.

### Execution and failure limits [ᐞ](#table-of-contents)

<a id="hook-execution-and-failure-limits"></a>

Hooks run where the selected agent runtime runs, not necessarily in the PHP
container. A hook may use a documented local shell and Git for read-only
preflight and may check Docker availability without starting services. It must
not run repository PHP, Composer, Python, Node, tests, or linters on the host;
project tooling retains the existing container boundary. Document each actual
executable and version requirement, working directory, supported platform, and
missing-dependency behavior with the hook. Do not install dependencies, start
services, change repository files or Git state, or launch background processes
from a hook.

Set an explicit `timeoutSec` no greater than five seconds and keep normal
execution shorter. A timeout can let a tool call proceed through normal
permission handling. In the documented Copilot runtime, a `preToolUse` command
error denies the call, but a timeout does not; these facts do not guarantee
equivalent behavior in another client. Report missing prerequisites and failures
without printing sensitive input. Do not present an unavailable or timed-out
hook as a successful check.

Completion reminders must not block planning or questions, force another agent
turn, or create a continuation loop. If reliable task-completion evidence or an
advisory channel is unavailable, omit the reminder and report that limitation.
No hook may commit, push, dispatch a workflow, or grant permission.

For each implementation, add focused synthetic-payload tests for its supported
event, input shapes, working directories, failures, and output. Check configured
paths and metadata with the existing checker. Static checks do not prove that a
client loads or enforces hooks; run a separately authorized, non-production
scenario in each intended client and report unverified paths explicitly.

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
  checks skill and agent metadata, local agent references, repository hook
  configuration, skill index coverage, and local Markdown links and anchors. It
  does not inspect hook behavior, fetch external links, or verify client
  capabilities and permissions.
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
