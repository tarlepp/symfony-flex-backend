# What is this?

<a id="what-is-this"></a>

A practical introduction to this project's AI guidance, agents, skills, hooks,
and automation: who does what, how work moves between them, and where you stay
in control. Start here if the individual references feel too detailed.

This is a visual explanation, not a new workflow or permission grant. The
[agent workflow reference](FEATURE_AGENTS.md) defines the detailed contracts, and
the [skills index](../.github/skills/README.md) lists available workflows.
[Repository instructions](../AGENTS.md) still apply.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [AI development map](#ai-development-map)
    * [Agents versus skills](#agents-versus-skills)
    * [Meet the agents](#meet-the-agents)
    * [From request to verified result](#from-request-to-verified-result)
    * [When verification finds a problem](#when-verification-finds-a-problem)
    * [When branches conflict](#when-branches-conflict)
    * [When a CVE blocks CI](#when-a-cve-blocks-ci)
    * [Reusable dependency assessment request](#reusable-dependency-assessment-request)
    * [How skills support the agents](#how-skills-support-the-agents)
    * [Reusable code-review request](#reusable-code-review-request)
    * [Reusable documentation review request](#reusable-documentation-review-request)
    * [Choose a starting skill](#choose-a-starting-skill)
    * [Reusable test request](#reusable-test-request)
    * [Your first request](#your-first-request)
    * [Reusable feature request](#reusable-feature-request)
    * [Reusable API change request](#reusable-api-change-request)
    * [Reusable bug requests](#reusable-bug-requests)
    * [Reusable refactoring request](#reusable-refactoring-request)
    * [Reading the outcome](#reading-the-outcome)
    * [Reusable CI investigation request](#reusable-ci-investigation-request)
    * [Reusable PR planning request](#reusable-pr-planning-request)
    * [Where to go next](#where-to-go-next)

## AI development map [ᐞ](#table-of-contents)

<a id="ai-development-map"></a>

Use the [README inventory][ai-inventory] for the canonical reading order and the
[ownership map][ai-ownership] when changing guidance. The repository code, configuration,
and CI determine what actually runs on a given revision.

| Part | Purpose and starting point |
| --- | --- |
| Instructions | [`AGENTS.md`](../AGENTS.md) contains repository-wide requirements; the [Copilot entry point](../.github/copilot-instructions.md) links to them. [`CLAUDE.md`](../CLAUDE.md) adds architecture and workflow context. |
| Agents | [Agent roles and routing](FEATURE_AGENTS.md#agents-and-routing) describe the profiles in `.github/agents/` and their approval and handoff limits. |
| Skills | The [skills index](../.github/skills/README.md) lists task-specific references. [Shared guidance](../.github/skills/shared-guidance.md) owns common branch, approval, validation, and handoff rules. |
| Prompts | The reusable requests on this page are copyable chat text, not native `.prompt.md` commands. Start with a [feature](#reusable-feature-request), [bug](#reusable-bug-requests), [review](#reusable-code-review-request), or [PR planning](#reusable-pr-planning-request) request. |
| Hooks | The [hook contract](AI_RULES.md#repository-hook-contract) defines events and safety limits. Inspect `.github/hooks/*.json` in the checked-out revision to see what is configured; the contract alone does not install a hook. |
| Clients | [Client setup](AI_AGENT_CLIENT_SETUP.md) covers IDE tools and hook verification. [Compatibility and limitations](FEATURE_AGENTS.md#compatibility-and-limitations) covers discovery, delegation, and evidence. |
| Automation | The [CI and maintenance guide](GITHUB_WORKFLOWS.md#security-and-maintenance-workflows) describes repository automation and its actual execution boundaries. |

Rule-based, non-inference automation includes checks, dependency update discovery,
and [automatic PR rebasing][auto-rebase]. The [conflict][conflict] workflow combines
Copilot inference with trusted preparation, independent verification, and bounded
publication. The AI does not choose the publication target or write the branch
directly. A successful discovery or static check alone does not prove that
inference, publication, client discovery, or delegation worked.

For documentation changes, run the following from the repository root on the
Docker host with the development services running:

```bash
make lint-markdown
make check-skills
```

These checks cover Markdown, local links, and supported metadata. They do not
exercise clients or hosted workflows. Record live-client and hosted-run evidence
separately, or identify those paths as unverified. Hooks and agent profiles do
not replace permissions, branch protection, review, or per-action approval.

## Agents versus skills [ᐞ](#table-of-contents)

<a id="agents-versus-skills"></a>

Think of **agents as teammates with defined jobs** and **skills as playbooks
they can consult**. An agent has a role, allowed tools, and rules for handing
work to another agent. A skill describes how to approach a particular kind of
task using this repository's patterns.

| Concept | Answers | Example |
| --- | --- | --- |
| Agent | Who owns this step? | `verifier` checks independently. |
| Skill | How should we approach it? | `write-tests` explains testing. |
| Repository instructions | What rules apply? | Preserve unrelated work. |
| Client tools | What can run here? | Editing, commands, delegation. |

A skill is not another agent, does not run itself, and cannot grant tools or
approve changes. Using a skill does not automatically start the feature-agent
chain. The diagrams below describe the intended workflow, not a guarantee that
every Copilot client supports it.

Diagrams use Mermaid, as in the [CI execution guide](GITHUB_WORKFLOWS.md#core-ci-execution).
View this page on GitHub or in a Mermaid-capable Markdown preview. Each diagram
has a prose explanation so the guide also works when diagrams appear as source
text.

## Meet the agents [ᐞ](#table-of-contents)

<a id="meet-the-agents"></a>

You select **feature-lead** and stay in that conversation. The other agents are
hidden specialists, called only through their approved routes.

| Agent | Plain-language job | Important boundary |
| --- | --- | --- |
| [feature-lead](../.github/agents/feature-lead.agent.md) | Your point of contact: clarifies the request, asks for approvals, reports the result. | Does not edit files or run commands. |
| [feature-architect](../.github/agents/feature-architect.agent.md) | Studies the repository and proposes a concrete design. | Does not implement; delegates only an approved plan. |
| [implementer](../.github/agents/implementer.agent.md) | Writes the approved changes, tests, and related documentation. | Pauses during verification and bounded conflict/CVE work. |
| [verifier](../.github/agents/verifier.agent.md) | Independently inspects and checks the final result. | Does not edit or run fixers. |
| [conflict-resolver](../.github/agents/conflict-resolver.agent.md) | Resolves authorized Git rebase conflicts without losing either side's intent. | Called only by an implementer; cannot delegate or publish. |
| [cve-fixer](../.github/agents/cve-fixer.agent.md) | Fixes approved CVE findings with scoped package updates and CI-backed checks. | Called only by an implementer; cannot delegate, publish, or suppress findings. |
| [bug-reproducer](../.github/agents/bug-reproducer.agent.md) | Reproduces reported bugs without editing. | Called by an implementer; returns evidence or a blocker. |
| [code-reviewer](../.github/agents/code-reviewer.agent.md) | Reviews feature and bug diffs for defects. | Read-only; does not replace the verifier. |
| [refactoring](../.github/agents/refactoring.agent.md) | Recommends focused behavior-preserving improvements. | Read-only; the implementer owns edits. |

Tool lists help clients expose the right capabilities; they are not security
isolation. Actual discovery, tools, and nesting vary by client. See
[compatibility and limitations](FEATURE_AGENTS.md#compatibility-and-limitations)
before relying on the chain.

## From request to verified result [ᐞ](#table-of-contents)

<a id="from-request-to-verified-result"></a>

There are **two separate approval stops**: confirming what you want, then
approving how to build it. Branch/base selection and handling of existing work
must also be authorized before changes begin.

```mermaid
sequenceDiagram
    actor User
    participant Lead as feature-lead
    participant Architect as feature-architect
    participant Writer as implementer
    participant Check as verifier
    User->>Lead: Describe the problem and expected behavior
    Lead-->>User: Clarify and present a feature brief
    User->>Lead: Explicitly confirm the brief
    Lead->>Architect: Design mode with confirmed brief
    Architect-->>Lead: Evidence, plan, risks, and checks
    Lead-->>User: Present recommended design for approval
    User->>Lead: Explicitly approve design and branch/worktree handling
    Lead->>Architect: Deliver mode with approval evidence
    Architect->>Writer: Implement the approved plan
    Writer->>Check: Finished changes and verification context
    Note over Writer,Check: Initial implementer pauses during verification
    Check-->>Writer: Independent report, including any repairs
    Writer-->>Architect: Final changes and unchanged verification report
    Architect-->>Lead: Implementation and verification reports
    Lead-->>User: Outcome, checks, remaining gaps, commit proposals if applicable
```

The architect is called first to design, then again to deliver the approved
plan. Reports return through existing callers; nobody starts another lead. A
detailed original request is not a substitute for either approval. If the
approved design no longer fits, the lead brings the decision back to you instead
of allowing a specialist to silently change scope.

For features and bug fixes, the implementer runs a failing test before the
change and invokes both read-only reviewers before staging. For bugs, the
architect first requests diagnostic-only reproduction through the implementer.
See the [test-first workflow](FEATURE_AGENTS.md#tdd-and-review) for blockers and
repair routing.

## When verification finds a problem [ᐞ](#table-of-contents)

<a id="when-verification-finds-a-problem"></a>

The verifier can ask a **separate repair-only implementer** to fix a concrete,
in-scope defect. The original implementer stays paused. The repair worker
returns to the same verifier, which inspects and checks the repairs itself.

```mermaid
sequenceDiagram
    participant Initial as Initial implementer (paused)
    participant Check as Existing verifier
    participant Repair as Repair-only implementer
    Note over Check,Repair: At most two cumulative defect-repair rounds
    Check->>Repair: Approved context, findings, and repair round
    Repair-->>Check: Repairs, changed paths, and check outcomes
    Note over Check: Independently inspect and rerun affected checks
    Check-->>Initial: PASS, FAIL, or BLOCKED with evidence
```

The repair worker must not start a new verifier. Restarting or resuming a task
does not reset the two-round budget. More rounds, changed requirements, or
design changes need explicit user authorization through the lead.

Every handoff carries the relevant approvals, original baseline, accumulated
changes, findings, and repair history. Think of this as the task's shared case
file: a repair must not forget earlier work or treat it as unrelated.

## When branches conflict [ᐞ](#table-of-contents)

<a id="when-branches-conflict"></a>

Conflict resolution is a **rebase workflow, not branch synchronization by
merge**. It applies when rebasing onto an approved base or restacking a child
after its parent changes. Conflicting requirements still go to the lead. An
active merge requires an authorized recovery decision, not automatic
continuation.

```mermaid
sequenceDiagram
    participant Writer as Calling implementer
    participant Resolver as conflict-resolver
    participant Skill as resolve-git-conflicts skill
    Writer->>Resolver: Task context, Git state, and explicit authorization
    Note over Writer: Pause all edits and commands
    Resolver-->>Skill: Consult rebase and restacking guidance
    Note over Resolver: Inspect both sides and preserve intended behavior
    Note over Resolver: Continue only the specifically authorized rebase
    Resolver-->>Writer: RESOLVED or BLOCKED, state, paths, and evidence
    Note over Writer: Inspect result and invalidate affected earlier checks
```

The skill interaction is a reference lookup, not delegation to another worker.
The resolver cannot invoke agents or push changes. Approving conflict edits
alone does not authorize starting or continuing a rebase. Unclear intent,
missing authorization, or unavailable required tooling stops the work with the
exact partial Git state reported.

In initial mode, the implementer returns resolved work to verification. In
repair-only mode, it returns to the **existing verifier**. Resolving conflicts
does not reset the repair budget, and `RESOLVED` does not mean verifier `PASS`.

For stacked PRs, preserve the old parent tip and replay only the child's commits
onto the new target. Merge the parent PR first, then retarget/restack the child
as described in the [stacked PR procedure](REQUIRED_CHECKS.md#stacked-pull-requests).
Merging a parent PR is distinct from merging a base branch into a conflicted
task branch. See the [conflict skill](../.github/skills/resolve-git-conflicts/SKILL.md)
for safeguards.

## When a CVE blocks CI [ᐞ](#table-of-contents)

<a id="when-a-cve-blocks-ci"></a>

Bring the failing CI job or advisory to **feature-lead**, not the hidden fixer.
The same brief and design approval stops apply. The architect identifies the
affected package/artifact and recommends a compatible remediation with scanner
proof. The implementer may then delegate the approved bounded scope to
**cve-fixer** while paused.

```mermaid
sequenceDiagram
    participant Writer as Calling implementer
    participant Fixer as cve-fixer
    participant Check as Existing verifier
    Writer->>Fixer: Approved scope, CVE evidence, baseline, repair count
    Note over Writer: Pause all edits and commands
    Fixer-->>Writer: FIXED or BLOCKED, paths, versions, scan evidence
    Writer->>Check: Initial handoff or repair-only return
    Note over Check: Independently inspect final-commit CI and coverage
```

For a verification defect, the existing verifier calls a repair-only
implementer, which may call the fixer while the verifier waits. The fixer never
calls another agent, publishes changes, weakens scanner gates, or resets the
two-round repair budget. Its `FIXED` result is not verifier `PASS`. Missing
evidence, unavailable compatible fixes, or unsupported routing remain `BLOCKED`.
See the [CVE contract](FEATURE_AGENTS.md#cve-remediation) for the complete handoff
and client limits.

The plan names only CVE-affected package updates and necessary dependencies, not
blanket upgrades or documentation changes. It covers both application and tool
Composer packages as well as affected image packages. CI can supply the checks
it actually covers; pending or skipped jobs are not passing evidence. For
packages shared by image targets, each affected image needs installed-version
and blocking-scan evidence. Cached-build checks must also prove the fix actually
executes; one clean image is not enough.

## Reusable dependency assessment request [ᐞ](#table-of-contents)

<a id="reusable-dependency-assessment-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Replace the placeholders with the available scope and evidence.

```text
Assess <dependency update or reported vulnerability> without changing files.

Scope: <packages, images, tools, or "please identify the affected inputs">.
Evidence: <advisory ID, failed run and job, or update request>.
Constraints: <supported versions, excluded upgrades, and compatibility needs>.

Inspect the relevant manifests, locks, artifacts, and upstream evidence. Identify
installed and candidate versions, affected components, compatibility risks, and
the smallest suitable update. For a vulnerability, identify fixed versions,
distinguish applicability from the failing gate, and identify the scanner
evidence needed to verify a fix. Report missing evidence, incompatible fixes,
and checks not performed. Propose the next step without editing files, changing
dependencies, or dispatching workflows.
```

For routine Composer updates, see [update-dependencies](../.github/skills/update-dependencies/SKILL.md).
For a reported CVE or failing vulnerability gate, start with [fix-cve](../.github/skills/fix-cve/SKILL.md)
and follow the relevant package or image guidance.

This assessment does not approve a fix, a workflow dispatch, or a Git action. It
is a copyable chat request, not a `.prompt.md` slash command.

## How skills support the agents [ᐞ](#table-of-contents)

<a id="how-skills-support-the-agents"></a>

Agents select references by the work at hand, not by a fixed one-skill-per-agent
assignment. The same skill can help the architect plan, the implementer build,
and the verifier understand what needs checking.

```mermaid
flowchart LR
    Lead["feature-lead"] -.-> Index["Skills index"]
    Architect["feature-architect"] -.-> Domain["Relevant task skills"]
    Writer["implementer"] -.-> Domain
    Check["verifier"] -.-> Domain
    Domain -.-> Tests["write-tests for PHPUnit"]
    Resolver["conflict-resolver"] -.-> Git["resolve-git-conflicts"]
    Fixer["cve-fixer"] -.-> CVE["fix-cve"]
    Domain -.-> Shared["Shared workflow guidance"]
    Git -.-> Shared
    CVE -.-> Shared
```

Here **dotted arrows mean consultation, not agent calls or mandatory execution
order**. The design-only architect does not run a skill's implementation steps.
The verifier does not gain editing permission by reading a skill.

Skills remain supporting references: missing skill-selection records do not
block delivery or verification. Actual approvals and required evidence still
matter, and any host requirement for native skill invocation still applies.
Consulting a skill does not require running every command mentioned in it;
checks are selected from the actual changes and affected behavior.

For shell and Python tooling regressions, use the [tooling skill](../.github/skills/maintain-development-tooling/SKILL.md)
instead of treating the PHPUnit skill as the test runner for those scripts.

## Reusable code-review request [ᐞ](#table-of-contents)

<a id="reusable-code-review-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Replace the placeholders and clarify whether the review covers
a pull request, branch comparison, or local changes.

```text
Review <pull request, branch comparison, or local changes> without editing files.

Baseline and scope: <base revision and intended changed paths>.
Expected behavior: <requirements and acceptance criteria>.
Available evidence: <relevant test results or "not available">.

Ask for a missing baseline or scope and report inaccessible changes.
Inspect the changes and relevant callers for actionable defects and regressions.
Include untracked files when they are part of the specified scope. Report each
finding with severity, file and line, impact, and supporting evidence. If there
are no actionable findings, say so and identify the content reviewed. State
unavailable evidence and remaining uncertainty; do not assume checks passed.
```

This is a copyable chat request, not a `.prompt.md` slash command. A review does
not authorize edits or Git actions. It does not replace required reviewers or
independent verification.

See the [review workflow](FEATURE_AGENTS.md#tdd-and-review).

## Reusable documentation review request [ᐞ](#table-of-contents)

<a id="reusable-documentation-review-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Specify the documentation and its audience. For a review of
changed documentation, also identify the comparison baseline.

```text
Review <documentation paths, PR, or branch comparison> without editing files
or executing the documented examples.

Audience and purpose: <who uses the documentation and what it should explain>.
Baseline: <comparison base for changes, or "review current documentation">.
Source references: <implementation, configuration, scripts, CI, or "investigate">.
Available evidence: <check results or observed behavior, or "not available">.
Scope and non-goals: <topics to review and excluded work>.

Compare the documentation with current repository behavior and authoritative
sources. Check factual accuracy, prerequisites, complete commands, working
directories, host/container boundaries, links, anchors, and internal consistency.
Identify missing steps and contradictions that could mislead the reader.

Report each actionable finding with severity, file and line, supporting evidence,
and a proposed correction. Explain whether the discrepancy belongs in
documentation or implementation without fixing either.
If there are no actionable findings, say so and identify the content reviewed.
State inaccessible sources and unverified examples. Passing Markdown or link
checks alone does not prove that an example works.
```

Use the [documentation ownership map](AI_RULES.md#documentation-ownership) and
[writing rules](../.github/skills/shared-guidance.md#updating-documentation) for
review context.

Consult [maintain-ai-guidance](../.github/skills/maintain-ai-guidance/SKILL.md)
for AI documentation.

[update-api-documentation](../.github/skills/update-api-documentation/SKILL.md)
covers OpenAPI-specific evidence.

This is a copyable chat request, not a `.prompt.md` slash command. A review does
not authorize edits, execution of setup or deployment examples, or Git actions.

## Choose a starting skill [ᐞ](#table-of-contents)

<a id="choose-a-starting-skill"></a>

These are common entry points, not another complete inventory. Follow the
[skills index](../.github/skills/README.md#available-skills) for every skill and
its precise trigger.

| Your task | Start with | Add references for the layers actually changing |
| --- | --- | --- |
| Add a CRUD API resource | [add-rest-resource](../.github/skills/add-rest-resource/SKILL.md) | Entities/migrations, DTO mapping, queries, security, and tests. |
| Add a non-CRUD endpoint | [add-custom-api-endpoint](../.github/skills/add-custom-api-endpoint/SKILL.md) | Input validation, authentication, response contract, and OpenAPI. |
| Diagnose a failure | [debug](../.github/skills/debug/SKILL.md) | The affected subsystem and the applicable PHPUnit or tooling regression guidance. |
| Change authentication or permissions | [implement-api-authentication](../.github/skills/implement-api-authentication/SKILL.md) | [add-security-voter](../.github/skills/add-security-voter/SKILL.md) for subject-based decisions. |
| Change developer scripts or Make targets | [maintain-development-tooling](../.github/skills/maintain-development-tooling/SKILL.md) | Container boundaries and script regressions. |
| Change containers or CI behavior | [update-docker-environment](../.github/skills/update-docker-environment/SKILL.md) or [update-github-workflows](../.github/skills/update-github-workflows/SKILL.md) | Image-pin and Action-pin skills only when those inputs change. |
| Update Composer packages | [update-dependencies](../.github/skills/update-dependencies/SKILL.md) | Runtime baseline or Symfony recipes when affected. |
| Update image or Action pins | [update-docker-images](../.github/skills/update-docker-images/SKILL.md) or [update-github-actions](../.github/skills/update-github-actions/SKILL.md) | Use both when the approved scope includes both kinds of pin. |
| Fix a reported CVE | [fix-cve](../.github/skills/fix-cve/SKILL.md) | Owning dependency/image/workflow skills and CI-backed scanner evidence. |
| Maintain agents or skills | [maintain-ai-guidance](../.github/skills/maintain-ai-guidance/SKILL.md) | Contract/routing review and documentation checks. |
| Resolve a rebase conflict | [resolve-git-conflicts](../.github/skills/resolve-git-conflicts/SKILL.md) | Explicit Git authorization and affected behavior checks. |

For example, adding a resource with a new entity and input validation may use
several skills. Changing a DTO alone should not trigger resource scaffolding, a
migration, or a full unrelated test suite.

## Reusable test request [ᐞ](#table-of-contents)

<a id="reusable-test-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Replace the placeholders with the behavior and scope to test.

```text
Identify and add focused tests for <behavior and affected paths>.

Expected behavior: <observable outcomes and relevant edge cases>.
Existing evidence: <known tests or results, or "please investigate">.
Constraints and non-goals: <scope, dependencies, and excluded changes>.

Inspect existing tests and identify meaningful coverage gaps. Add tests at the
appropriate behavior boundary using existing helpers and conventions. Run the
smallest relevant checks in the required environment, and report exact results
and anything not verified. Do not change application behavior or weaken existing
assertions; report an observed defect rather than fixing it without approval.
```

Consult [write-tests](../.github/skills/write-tests/SKILL.md) for PHPUnit.

For tooling regressions, use the relevant script guidance in the skills index.

The [testing guide](TESTING.md#selecting-validation) explains check selection.

This request does not replace approvals or required workflows. It is a copyable
chat request, not a `.prompt.md` slash command.

## Your first request [ᐞ](#table-of-contents)

<a id="your-first-request"></a>

Open the repository in a supported Copilot client and select `feature-lead`.
Check the [client setup and limitations](FEATURE_AGENTS.md#using-the-agents) first
if agents or tools are missing. Paste a concrete request such as:

```text
Add an authenticated endpoint that returns the current user's timezone.
Expected behavior: return the saved timezone, using the existing API format.
Acceptance criteria: authenticated requests succeed; anonymous requests fail.
Non-goals: no user-editing endpoint and no new authentication mechanism.
Please clarify the brief and propose a design before implementation.
```

This is an example request, not approval to implement it. Answer the lead's
questions, confirm the brief, review the design, and authorize branch/base
selection and existing-work handling. Remain in the lead conversation; do not
select a hidden specialist to bypass a stop.

If development services are stopped, start them from the repository root on the
Docker host before requesting implementation:

```bash
make daemon
```

If the host cannot support required nested delegation, the workflow reports
`BLOCKED`; profiles cannot enable unsupported capabilities. The deepest
repair-only conflict resolver or CVE fixer reaches nesting level five in VS Code
Local. That limit is not a claim of equivalent support in CLI or JetBrains.

## Reusable feature request [ᐞ](#table-of-contents)

<a id="reusable-feature-request"></a>

Copy this template into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Replace the placeholders with the information available and
leave unknowns for the agent to clarify. Select `feature-lead` when the client
supports the [feature-agent workflow](FEATURE_AGENTS.md#using-the-agents).

```text
Help me add a backend feature for <user problem and intended audience>.

Expected behavior: <observable result and affected API or command>.
Acceptance criteria: <success cases, failure cases, and relevant permissions>.
Constraints and non-goals: <compatibility requirements and excluded work>.
Relevant context: <known paths, examples, or "please investigate">.

Clarify missing requirements and propose a design before implementation.
Use relevant repository instructions and task-specific skills.
```

For CRUD resources and custom endpoints, consult the relevant skills in the
[skills index](../.github/skills/README.md).

The template is a request, not approval of the brief, design, or Git actions.
Follow the [feature-agent approvals](FEATURE_AGENTS.md#approvals-and-repair-loop).

This is a copyable chat request, not a `.prompt.md` slash command. VS Code
[prompt files](https://code.visualstudio.com/docs/agent-customization/prompt-files)
are limited to its deprecated Local harness; Copilot CLI
[supports project skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills).
Client support for agent discovery and delegation differs. If the required
workflow is unavailable, report the blocker rather than bypassing it; see
[compatibility and limitations](FEATURE_AGENTS.md#compatibility-and-limitations).

## Reusable API change request [ᐞ](#table-of-contents)

<a id="reusable-api-change-request"></a>

Use the [feature request](#reusable-feature-request) client and approval guidance.
Copy this template for a new endpoint or a change to an existing API contract.
Replace the placeholders and leave unknown decisions for clarification.

```text
Help me add or change <API resource, endpoint, or field and intended behavior>.

Route and method: <existing or proposed path and HTTP method, or "investigate">.
Inputs: <path, query, and body fields; types, requiredness, and defaults>.
Partial updates: <omitted versus explicit null behavior, if applicable>.
Responses: <success status and shape; validation and other error responses>.
Access: <permitted identities, roles, and subject-based permissions>.
Side effects: <persistence, relationships, or other observable changes>.
Compatibility and non-goals: <existing clients to preserve and excluded work>.
Acceptance criteria: <success, invalid input, anonymous, and forbidden cases>.
Relevant context: <known controllers, DTOs, tests, or "please investigate">.

Clarify missing requirements and propose the API contract and design before
implementation. Reuse existing resources, services, DTO mappings, and security
patterns. Preserve sensitive-field exclusions and existing authorization.
Keep omitted and explicit values distinct where the operation requires it.
Add a migration only if persisted entity mapping changes.

Verify the changed contract through real HTTP tests, including status, response
shape, validation, permissions, and meaningful side effects. Keep OpenAPI
metadata aligned with actual inputs, serialization, errors, and access policy.
```

Choose [add-rest-resource](../.github/skills/add-rest-resource/SKILL.md) for CRUD
resources or [add-custom-api-endpoint](../.github/skills/add-custom-api-endpoint/SKILL.md)
for non-CRUD endpoints. For narrower changes, use only the affected layer's
guidance: [DTO mapping](../.github/skills/add-api-dto-mapping/SKILL.md),
[API response contracts](../.github/skills/update-api-response-contract/SKILL.md),
[authentication](../.github/skills/implement-api-authentication/SKILL.md), or
[API documentation](../.github/skills/update-api-documentation/SKILL.md).

This is a copyable chat request, not a `.prompt.md` slash command or permission
to change an API without the required approvals. A field-only change does not
require scaffolding a new resource or changing the database.

## Reusable bug requests [ᐞ](#table-of-contents)

<a id="reusable-bug-requests"></a>

Use the [feature request](#reusable-feature-request) client and approval guidance.

For diagnosis without a fix, replace the placeholders and submit:

```text
Help me diagnose <observed symptom> without changing files.

Expected behavior: <what should happen>.
Actual behavior: <what happens instead>.
Reproduction: <steps, inputs, and environment, or "not yet known">.
Evidence: <relevant errors, test names, or paths, without secrets>.

Clarify missing details, reproduce the issue if possible, and report the
evidence, likely cause, and any uncertainty. Do not implement a fix.
```

For a fix, use a separate request or extend the diagnosis with:

```text
Help me fix <observed symptom>.

Expected behavior: <what should happen>.
Actual behavior: <what happens instead>.
Reproduction and evidence: <steps and results, or "please investigate">.
Constraints and non-goals: <affected behavior and excluded work>.

Clarify missing details and propose a design before implementation. Follow the
repository bug workflow, including reproduction and a failing regression before
the fix. Report a blocker if the required evidence is unavailable.
```

The [debug skill](../.github/skills/debug/SKILL.md) describes diagnosis.

Follow the [bug workflow](FEATURE_AGENTS.md#tdd-and-review).

A request to fix a bug does not replace the required approvals or permit
production changes during diagnosis.

## Reusable refactoring request [ᐞ](#table-of-contents)

<a id="reusable-refactoring-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Replace the placeholders with the intended scope and behavior.

```text
Review <paths or changes> for a behavior-preserving refactoring.

Current behavior to preserve: <observable contracts and compatibility needs>.
Scope and non-goals: <allowed paths and excluded changes>.
Existing evidence: <relevant tests or "please investigate">.

Identify concrete improvements that reduce meaningful complexity. Explain the
benefit, risks, and affected test boundaries for each suggestion. Distinguish
defects from optional improvements, and say when no refactoring is warranted.
Propose a focused plan without editing files; wait for approval before making
changes. Report missing context or validation evidence.
```

An approved refactor must preserve behavior and use checks appropriate to the
affected boundaries. Follow existing review and approval requirements; this
request does not replace independent verification.

This is a copyable chat request, not a `.prompt.md` slash command.

## Reading the outcome [ᐞ](#table-of-contents)

<a id="reading-the-outcome"></a>

| Result | What it tells you |
| --- | --- |
| Verifier `PASS` | Criteria verified, checks passed, no actionable findings. |
| Verifier `FAIL` | Actionable defects remain. |
| `BLOCKED` | Missing approval, evidence, tooling, or a necessary decision. |
| Resolver `RESOLVED` | Rebase finished; verification still needed. |
| CVE fixer `FIXED` | Assigned fixes checked; verification still needed. |

A useful handoff names the changed files, exact checks and results, findings and
repairs, and remaining gaps. Read "not verified" literally: passing Markdown
checks does not prove that a client discovers agents or delegates correctly.
Implementation success alone is not independent verification. A blocker report
must preserve known defects, not hide them behind missing evidence.

When resuming blocked work, keep the same approved context, original baseline,
accumulated changes, and repair count. Resolve the specific blocker with the
lead instead of asking another specialist to start over.

## Reusable CI investigation request [ᐞ](#table-of-contents)

<a id="reusable-ci-investigation-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Provide the affected run and job so the investigation uses the
right revision and attempt.

```text
Investigate the CI failure at <run URL and failed job or check>.

Revision and context: <commit, branch or PR, and run attempt if known>.
Expected result: <what should pass>.
Evidence: <relevant error or "please inspect the run">.

Inspect the failed step and relevant upstream jobs, workflow, and callers.
Distinguish observed failures from hypotheses and environment issues. Report
the evidence, likely cause, uncertainty, and a focused reproduction or next
step. Do not edit files, rerun workflows, or publish changes as part of this
investigation. Report missing logs or access as a limitation.
```

Keep logs and examples free of secrets.

See [CI troubleshooting](GITHUB_WORKFLOWS.md#troubleshooting).

See [local reproduction](GITHUB_WORKFLOWS.md#reproducing-checks-locally).

Any subsequent fix, workflow rerun, or state-changing Git action needs approval.
This copyable request is not a `.prompt.md` slash command.

## Reusable PR planning request [ᐞ](#table-of-contents)

<a id="reusable-pr-planning-request"></a>

Copy this request into a VS Code Copilot chat or Copilot CLI session opened in
this repository. Describe the change and any required base or delivery order.

```text
Plan pull requests for <change request>. Do not edit files, run implementation
or tests, or perform state-changing Git or GitHub operations.

Outcome and acceptance criteria: <required behavior and success conditions>.
Scope and non-goals: <included work and excluded changes>.
Constraints: <compatibility, deployment, and required delivery order>.
Requested base: <master or an explicitly requested parent branch>.
Existing work: <relevant branches, PRs, and local changes, or "investigate">.
Available evidence: <implementation, tests, and check results, or "investigate">.

Inspect relevant implementation, tests, documentation, and available Git/PR
history read-only. Do not assume references are current or the checked-out
branch is the intended base. Distinguish verified dependencies from assumptions.

Compare one cohesive PR, independent PRs, and a dependency stack. Recommend
meaningful review boundaries, not a separate PR for every file, layer, or commit.
Sharing files alone does not establish a dependency. Keep changes together when
splitting would create an unsafe intermediate or deployment state.

For each proposed PR, state its purpose, grouped changes, base, dependencies,
validation plan, safe merge and deployment boundary, and merge order. Include
related tests and documentation with the behavior they cover. Mark suggested
branches as proposed rather than existing.

For a stack, identify the specific unmerged parent changes each child needs.
Account for parent-first merges, later PRs staying draft, retargeting, restacks,
and repeated checks. Do not silently override a requested base or delivery order.
Confirm the intended parent with the user before executing a stack.

Explain the recommendation, a reasonable alternative, and their tradeoffs.
State missing evidence and assumptions. Ask for decisions when uncertainty
affects the structure, parent, or compatibility. A plan is not implementation
approval or proof that checks passed. Obtain fresh approval before each
subsequent state-changing Git or GitHub operation.
```

Use [plan-pull-requests](../.github/skills/plan-pull-requests/SKILL.md) for the
structure criteria.

Follow the [branch and approval rules](../.github/skills/shared-guidance.md#preparing-a-change)
before executing a plan.

This is a copyable chat request, not a `.prompt.md` slash command.

## Where to go next [ᐞ](#table-of-contents)

<a id="where-to-go-next"></a>

* [Agent workflow reference](FEATURE_AGENTS.md): permissions, handoffs, client setup,
  tool diagnostics, and validation details.
* [Skills index](../.github/skills/README.md): all playbooks and when to use them.
* [Shared guidance](../.github/skills/shared-guidance.md): branches, worktrees,
  checks, and final handoffs.
* [AI maintenance policy](AI_RULES.md): where new guidance belongs and how to avoid
  duplicate rules.
* [Validation selection](TESTING.md#selecting-validation): choose checks for the
  behavior and files actually affected.

[ai-inventory]: ../README.md#ai-assisted-development
[ai-ownership]: AI_RULES.md#documentation-ownership
[auto-rebase]: GITHUB_WORKFLOWS.md#automatic-pr-rebasing
[conflict]: GITHUB_WORKFLOWS.md#ai-conflict-resolution

---

[Back to previous](README.md)

[Back to main README.md](../README.md#ai-assisted-development)
