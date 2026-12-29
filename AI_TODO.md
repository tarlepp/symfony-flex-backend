# What is this?

<a id="what-is-this"></a>

The AI improvement backlog from the repository audit on 26 December 2026.
Implement the items one at a time, with focused validation and a separate pull
request for each item. The first implementation also introduces this backlog.

This document tracks work, not permissions or agent contracts. Follow
[repository instructions](AGENTS.md) and the [per-action approval rules](.github/skills/shared-guidance.md#preparing-a-change).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Audit overview](#audit-overview)
    * [Tasks](#tasks)
    * [Dependencies](#dependencies)
    * [Validation and delivery](#validation-and-delivery)

## Audit overview [ᐞ](#table-of-contents)

<a id="audit-overview"></a>

The audit found nine agent profiles, 33 indexed skills, copyable chat prompts,
documentation checks, and a Copilot-powered conflict-resolution workflow.
Repository-managed AI lifecycle hooks were absent. Static inspection found no
high-confidence contradictions in the agent routing and repair contracts.

Two confirmed issues need repair: conflict discovery fails on transient unknown
mergeability, and #4189 automatically closed #4175 without merging its
refactoring prompt. API, documentation-review, and PR-planning prompts were still
open in #4182, #4191, and #4195 at the audit snapshot.

Client behavior remains partly unverified. Hooks can be disabled and time out
without blocking a tool, so hooks must supplement existing permissions,
approvals, and CI rather than replace them.

## Tasks [ᐞ](#table-of-contents)

<a id="tasks"></a>

The order below is recommended, subject to the explicit dependencies.

A checked box means the item has landed on `master`, not merely that a branch
was implemented or a pull request opened. Record implementation progress and
publication separately.

* [x] **1. P1: Retry transient mergeability checks.**

  Status: landed in #4196.

  Reuse bounded metadata retries in conflict discovery. Cover transitions from
  unknown to clean or conflicting, and exhaustion. Preserve explicit failures,
  single-root selection, exclusions, and publication safeguards.
* [x] **2. P1: Recover the refactoring prompt.**

  Status: landed in #4175.

  Confirm the recovery approach for closed, unmerged #4175 and reopen or replace
  it with separate approval. Preserve the intended prompt and correct the
  obsolete operator example. Avoid closing references to PRs used only as
  regression examples.
* [x] **3. P1: Define the hook contract.**

  Status: landed in #4198.

  Specify supported clients, events, trust, payloads, execution boundaries,
  dependencies, privacy, timeouts, and continuation limits. Verify JetBrains
  support rather than assuming it. Obtain approval before changing role
  authority or permission behavior.
* [x] **4. P2: Extend AI metadata checks.**

  Status: landed in #4199 and #4201.

  Extend the existing checker for agent declarations and approved hook
  configuration, with focused fixtures for metadata, index coverage, links, and
  references. Wire hook paths into the appropriate CI checks. Static checks must
  not claim runtime compatibility.
* [x] **5. P1: Add a session-start preflight.**

  Status: landed in #4203.

  Report branch, existing work, relevant guidance, and container availability.
  Test payloads, working directories, and missing prerequisites. Do not start
  services, install dependencies, change Git state, or expose private
  configuration.
* [x] **6. P1: Add a bounded pre-tool guard.**

  Status: landed in #4204. The guard covers Git operations only. Detection of
  unsupported host execution is not implemented.

  Cover explicitly approved risky operations and unsupported host execution of
  repository tooling. Preserve normal permissions and per-action approvals. Test
  real tool payloads, malformed input, compound commands, denials, and timeout
  limitations.
* [ ] **7. P2: Add scoped completion reminders.**

  Status: dropped on 29 December 2026. The hook payload does not reliably
  identify a completed implementation task, and a reminder forces another turn,
  contrary to the hook contract.
* [x] **8. P2: Verify supported clients.**

  Status: verified on 29 December 2026. See the [hook compatibility
  evidence](doc/AI_RULES.md#hook-compatibility-evidence).

  Record client, version, harness, and bounded non-production evidence for
  loading and behavior of the hooks from items 5 and 6. Check CLI, VS Code, and
  intended JetBrains use. Unsupported or unavailable paths remain explicit
  limitations.
* [x] **9. P2: Verify hosted conflict publication.**

  Status: verified on 28 December 2026 with disposable root #4205 and child
  #4206, both closed without merging. Workflow run `52352762951` published the
  root and normal PR CI passed. The child was force-pushed only later, by the
  separate automatic rebase run `52354534421`. Exact lease and live-base guards
  were confirmed in the publisher code; their rejection paths were not exercised
  on the hosted runner.

  Use an approved disposable one-root documentation conflict after the retry
  repair lands. Verify real publication, exact leases, live-base checks, normal
  PR CI, and untouched children. Successful discovery with a skipped worker is
  not publication proof.
* [x] **10. P2: Land pending prompt PRs.**

  Status: landed in #4182, #4191, and #4195.

  Review and land #4182, #4191, and #4195 individually under fresh approvals.
  Preserve independent review boundaries and required checks. Do not reimplement
  existing prompt branches.
* [x] **11. P2: Document the complete AI map.**

  Status: landed in #4208.

  Expand existing overview and client guides with instructions, agents, skills,
  prompts, hooks, ownership, automation, and verification limits. Distinguish
  deterministic maintenance from AI inference, and static checks from runtime
  evidence.
* [ ] **12. P3: Clarify AI-only classification examples.** Explicitly cover
  agent profiles and agent/client guidance in branch-scope examples. Preserve
  the broader-scope rule for mixed changes. Omitted examples are a clarity gap,
  not proof of an existing runtime defect.

Native `.prompt.md` commands and GitHub cloud-agent setup are optional additions,
not confirmed defects. Assess them only when those clients are intended targets.

## Dependencies [ᐞ](#table-of-contents)

<a id="dependencies"></a>

| Item | Prerequisites | Reason |
| --- | --- | --- |
| 4 | 3 | Hook validation needs an approved contract. |
| 5, 6, 7 | 3, 4 | Implement hooks against approved and checked metadata. |
| 8 | 5, 6 | Live verification needs the implemented hooks. |
| 9 | 1 | Verify publication with the discovery repair in place. |

Items without listed prerequisites are independent. Sharing files does not
create a functional dependency. If an item needs an unmerged parent, confirm
that parent before preparing a stacked PR.

## Validation and delivery [ᐞ](#table-of-contents)

<a id="validation-and-delivery"></a>

Add focused regressions for each behavior change and select checks using the
[validation guide](doc/TESTING.md#selecting-validation).

Preserve test-first reproduction, required reviews, and independent verification
for bug fixes.

For this backlog and other Markdown changes, run these commands from the
repository root on the Docker host with the PHP development container running:

```bash
make lint-markdown
make check-skills
```

Record the exact checks, results, and limitations.

Record the PR and check its box when an item lands. Keep boxes unchecked while
awaiting merge. Recheck live PR and workflow status before acting on snapshot
references.

---

[Back to main README.md](README.md)
