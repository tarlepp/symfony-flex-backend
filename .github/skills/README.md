# What is this?

<a id="what-is-this"></a>

This directory contains task-specific AI skills for this repository. Each skill
provides a workflow grounded in the existing implementation, plus relevant
validation checks. Skills supplement the repository instructions; they do not
replace them.

For an introduction to how skills support the project agents, see
[AI agents and skills](../../doc/AI_AGENTS_AND_SKILLS.md), including interaction
diagrams and practical starting points.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Using skills](#using-skills)
    * [Choosing script skills](#choosing-script-skills)
    * [Available skills](#available-skills)
    * [Maintaining skills](#maintaining-skills)

## Using skills [ᐞ](#table-of-contents)

<a id="using-skills"></a>

Skills are additional references agents can consult when useful, not required
workflow gates. No matching skill, unavailable supporting references, or missing
skill-selection/loading records alone should block work. Repository instructions
and required checks still apply, including the [shared guidance](shared-guidance.md),
[repository instructions](../copilot-instructions.md) and [AI rules](../../doc/AI_RULES.md).
For the canonical AI documentation inventory and reading order, see the
[README's AI-assisted development section](../../README.md#ai-assisted-development).
Use related skills together when a task spans multiple concerns. Keep common
execution, validation, and handoff rules in the shared guidance rather than
duplicating them in every skill.

When consulting skills, start with the requested outcome and use additional
references only for layers the task actually changes:

* For a complete CRUD feature, start with [add-rest-resource](add-rest-resource/SKILL.md);
  use the entity, DTO, query, and testing skills for the affected parts. A
  DTO-only or query-only change does not require scaffolding a new resource.
* For a custom non-CRUD API operation, use [add-custom-api-endpoint](add-custom-api-endpoint/SKILL.md).
  Do not apply the generic CRUD workflow unless the endpoint actually needs
  those layers.
* For a project-specific Symfony validation rule, use [add-validation-constraint](add-validation-constraint/SKILL.md).
  When the constraint is used for API input, also follow the DTO mapping skill.
* For authentication flows or broad access policy, use
  [implement-api-authentication](implement-api-authentication/SKILL.md). For subject-based
  permissions, start with [add-security-voter](add-security-voter/SKILL.md).
* For diagnosing unexpected application behavior, runtime errors, or failing
  tests, use [debug](debug/SKILL.md).
* For PHPUnit tests, use [write-tests](write-tests/SKILL.md). For shell or Python
  tooling regressions, use [maintain-development-tooling](maintain-development-tooling/SKILL.md).
* For a reported CVE or failing vulnerability gate, start with [fix-cve](fix-cve/SKILL.md)
  to identify the affected artifact, choose the owning update workflow, and
  verify the fix with matching CI or focused local evidence. Routine upgrades
  remain in the dependency and image skills; a general security review is a
  separate task.
* For the supported PHP runtime baseline, start with [update-php-runtime](update-php-runtime/SKILL.md).
  For other Composer package versions, use [update-dependencies](update-dependencies/SKILL.md);
  for installed recipe scaffolding, use [update-symfony-recipes](update-symfony-recipes/SKILL.md);
  for settings and service wiring, use [update-application-configuration](update-application-configuration/SKILL.md).
* For image pins, use [update-docker-images](update-docker-images/SKILL.md).
* For Action pins, use [update-github-actions](update-github-actions/SKILL.md).
* For CI behavior and shared jobs, use [update-github-workflows](update-github-workflows/SKILL.md).
* Use the relevant skills together for approved updates spanning multiple scopes.
* For event handlers, use the [event-handling guide](../../doc/EVENT_HANDLING.md)
  to choose the listener or subscriber skill.
* For AI instructions, custom agent profiles, skill contracts, and their
  indexes, use [maintain-ai-guidance](maintain-ai-guidance/SKILL.md). Documentation
  checks do not prove live-client discovery or delegation.
* For authorized Git rebase conflicts or stacked PR restacking, use
  [resolve-git-conflicts](resolve-git-conflicts/SKILL.md). It does not grant permission
  to start, continue, or publish a rebase.
* For recommending a direct PR, independent PRs, or a stack, use
  [plan-pull-requests](plan-pull-requests/SKILL.md). It does not authorize Git changes
  or publishing.
* For shared output serialization, population groups, response formats, headers,
  or error envelopes, use [update-api-response-contract](update-api-response-contract/SKILL.md).
  Request DTO mapping alone does not establish the response contract.
* For request/login audit records, redaction, ignored paths, or their
  interaction with Monolog, use [update-request-logging](update-request-logging/SKILL.md).
  Database audit capture and diagnostic logs are separate sinks.
* For supported languages/locales, request locale selection, translation
  catalogs, or timezone behavior, use [update-localization](update-localization/SKILL.md).
  User preferences, translator fallback, and storage timezone are distinct
  contracts.
* For scripts and developer tooling, see [choosing script skills](#choosing-script-skills).
* For Docker build behavior, Compose services, entrypoints, runtime mounts, or
  Dev Container setup, use [update-docker-environment](update-docker-environment/SKILL.md).
  Image tag/digest-only changes remain in the image-update skill.
* For OpenAPI metadata, model schemas, reusable responses, security
  descriptions, or generated documentation areas, use [update-api-documentation](update-api-documentation/SKILL.md).
  Documentation availability alone does not establish contract accuracy.

## Choosing script skills [ᐞ](#table-of-contents)

<a id="choosing-script-skills"></a>

Start with the work being changed, then consult supporting skills for the
affected boundaries. Adding or changing a script also calls for the shared
script conventions, even when the main task is tooling behavior.

| Task | Start with | Add when relevant |
| --- | --- | --- |
| Change a Make target, checker exit status, or shell/Python regression | [maintain-development-tooling](maintain-development-tooling/SKILL.md) | [maintain-repository-scripts](maintain-repository-scripts/SKILL.md) for changed scripts; workflow or dependency skills for those contracts. |
| Move a script or update shared headers and caller lists | [maintain-repository-scripts](maintain-repository-scripts/SKILL.md) | The tooling skill for behavior, routing, and regression changes. |
| Document a tracked shell script | [document-shell-scripts](document-shell-scripts/SKILL.md) | Shared script conventions; the tooling skill if executable behavior changes. |
| Document a tracked Python script | [document-python-scripts](document-python-scripts/SKILL.md) | Shared script conventions; the tooling skill if executable behavior changes. |

## Available skills [ᐞ](#table-of-contents)

<a id="available-skills"></a>

| Skill | Use when |
| --- | --- |
| [add-api-dto-mapping](add-api-dto-mapping/SKILL.md) | Changing DTOs, validation, request mapping, or argument resolution. |
| [add-console-command](add-console-command/SKILL.md) | Adding or changing Symfony console commands and their CLI contracts. |
| [add-custom-api-endpoint](add-custom-api-endpoint/SKILL.md) | Adding or changing a custom API operation that does not fit the generic CRUD controller lifecycle. |
| [add-doctrine-entity](add-doctrine-entity/SKILL.md) | Changing persisted entities, ORM mappings, or migrations. |
| [add-doctrine-query](add-doctrine-query/SKILL.md) | Changing repository queries, filtering, search, sorting, or pagination. |
| [add-event-listener](add-event-listener/SKILL.md) | Changing Symfony event listeners or Doctrine lifecycle listeners. |
| [add-event-subscriber](add-event-subscriber/SKILL.md) | Changing Symfony event subscriptions, priorities, or subscriber behavior. |
| [add-rest-resource](add-rest-resource/SKILL.md) | Adding or extending a complete CRUD REST resource. |
| [add-security-voter](add-security-voter/SKILL.md) | Changing voters, subject-based permissions, or authorization call sites. |
| [add-validation-constraint](add-validation-constraint/SKILL.md) | Adding or changing a project-specific Symfony Validator constraint and validator. |
| [debug](debug/SKILL.md) | Diagnosing unexpected application behavior, runtime errors, or failing tests. |
| [document-python-scripts](document-python-scripts/SKILL.md) | Python-specific docstring, import and runner documentation safeguards. |
| [document-shell-scripts](document-shell-scripts/SKILL.md) | Shell-specific header placement, sourcing and quoting safeguards. |
| [fix-cve](fix-cve/SKILL.md) | Remediating reported CVEs or failing vulnerability gates with artifact evidence and original-scanner verification. |
| [implement-api-authentication](implement-api-authentication/SKILL.md) | Changing JWT/API-key authentication or broader access policy. |
| [maintain-ai-guidance](maintain-ai-guidance/SKILL.md) | Changing AI instructions, agent profiles, skill contracts, indexes, or approval and repair routing. |
| [maintain-development-tooling](maintain-development-tooling/SKILL.md) | Reviewing shell or Python readability or changing repository scripts, Make targets, checkers, container forwarding, or script regression tests. |
| [maintain-repository-scripts](maintain-repository-scripts/SKILL.md) | Shared script conventions for all languages, placement, tests and callers. |
| [plan-pull-requests](plan-pull-requests/SKILL.md) | Recommending direct, independent, or stacked PRs based on dependencies and reviewability. |
| [resolve-git-conflicts](resolve-git-conflicts/SKILL.md) | Resolving authorized Git rebase conflicts, including rewritten stacked PR parents. |
| [update-api-documentation](update-api-documentation/SKILL.md) | Changing OpenAPI metadata, schemas, reusable responses, security descriptions, or documentation areas. |
| [update-api-response-contract](update-api-response-contract/SKILL.md) | Changing shared response serialization, population groups, formats, headers, or error envelopes. |
| [update-application-configuration](update-application-configuration/SKILL.md) | Changing JSON settings, environment overrides, or Symfony service wiring. |
| [update-dependencies](update-dependencies/SKILL.md) | Updating application or tool Composer packages and lockfiles. |
| [update-docker-environment](update-docker-environment/SKILL.md) | Changing Docker build behavior, Compose services, entrypoints, runtime configuration, or Dev Container setup. |
| [update-docker-images](update-docker-images/SKILL.md) | Updating image tags and digest pins, including Compose and CI images. |
| [update-github-actions](update-github-actions/SKILL.md) | Updating action SHA pins or standalone workflow tool declarations. |
| [update-github-workflows](update-github-workflows/SKILL.md) | Changing CI triggers, jobs, prerequisite gates, matrices, or shared bootstrap behavior. |
| [update-localization](update-localization/SKILL.md) | Changing supported languages/locales, locale selection, translations, localization preferences, or timezone behavior. |
| [update-php-runtime](update-php-runtime/SKILL.md) | Changing the supported PHP version or coordinated PHP runtime baseline. |
| [update-request-logging](update-request-logging/SKILL.md) | Changing request/login logging, redaction, stored metadata, ignored paths, or diagnostic sink interactions. |
| [update-symfony-recipes](update-symfony-recipes/SKILL.md) | Inspecting recipe status, reviewing missing-recipe proposals, or updating installed Symfony Flex recipes. |
| [write-tests](write-tests/SKILL.md) | Adding or changing PHPUnit tests and choosing the appropriate test boundary. |

## Maintaining skills [ᐞ](#table-of-contents)

<a id="maintaining-skills"></a>

* Put each skill in `<skill-name>/SKILL.md` with YAML front matter containing
  its `name` and task-specific `description`.
* Use `# What is this?`, its anchor, a scope introduction, a link to shared
  guidance, and a table of contents. Include `Workflow` and `Validation`
  sections; add task-specific sections where needed.
* Give each section an explicit anchor and a table-of-contents return link. Keep
  the table of contents aligned with the actual headings.
* Link references to existing Markdown files using relative repository paths
  rather than formatting their paths only as inline code.
* End each skill with `Back to previous` linking to this index and
  `Back to main README.md` linking to the repository README.
* Put common preparation, contract clarification, test-selection rules,
  configuration linting, and documentation/handoff requirements in
  [shared guidance](shared-guidance.md). Keep concrete inspection targets, domain
  decisions, safety checks, and verification details in each skill.
* Preserve task-specific safety checks and behavior when harmonizing format.
  Update this index whenever skills are added, removed, renamed, or have their
  triggers changed. Compare the [visual guide's starting points](../../doc/AI_AGENTS_AND_SKILLS.md#choose-a-starting-skill)
  with the index and update affected examples; it need not list every skill.
* When reviewing a skill, check that its trigger and scope, domain decisions,
  relevant repository evidence, and behavior-specific verification are clear.
  Keep common handoff requirements in [shared guidance](shared-guidance.md#handoff);
  add domain-specific evidence or uncertainty only where the workflow needs it,
  not a mandatory reporting template to every skill.
* Before adding a skill or shared policy, follow the recurrence and non-overlap
  criteria in [AI rules](../../doc/AI_RULES.md#maintaining-task-specific-skills);
  prefer extending an existing skill or shared guidance.
* Check that front-matter names match directory names, every skill is listed
  exactly once, and local links and anchors resolve across repository Markdown
  files. Run `make check-skills` from the repository root on the Docker host or
  inside the PHP development container. See the [scripts guide](../../scripts/README.md#skill-documentation-checker)
  for direct invocation. Markdown lint alone does not verify these relationships.
* Verify referenced classes, commands, flags, and example files against the
  current repository. Distinguish required policy from illustrative examples; do
  not turn one implementation detail into an unconditional rule.
* Run `make lint-markdown` after documentation changes.

---

[Back to previous](../../README.md#ai-assisted-development)

[Back to main README.md](../../README.md)
