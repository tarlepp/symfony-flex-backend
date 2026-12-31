---
name: update-github-actions
description: Inspect and update SHA-pinned GitHub Actions in workflows and local composite actions using the repository's update checker, upstream tag verification, and CI validation.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when reviewing or updating external GitHub Action versions and
commit pins. It covers workflow references and dependencies inside local
composite actions, not arbitrary CI redesign or Composer and Docker upgrades. It
also covers release tag/commit declarations for standalone workflow tools in
`scripts/checks/workflow-validators.json`; preserve their separate binary checksum
pins. For job, trigger, or shared bootstrap behavior changes, use
[update-github-workflows](../update-github-workflows/SKILL.md).

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).
Read the [Actions update guide](../../../doc/ACTIONS_UPDATE.md) for command details.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Inspecting current pins](#inspecting-current-pins)
    * [Workflow](#workflow)
    * [Validation](#validation)

## Inspecting current pins [ᐞ](#table-of-contents)

<a id="inspecting-current-pins"></a>

Use the existing `scripts/checks/check-action-updates.sh`; it reports findings
and optionally writes an Action candidate plan but does not edit pins. The
scheduled/manual workflow uses that plan to propose Action updates, including
major versions and moved tags, for human review; it does not update tools. From
the repository root on the Docker host with the PHP development service running,
or inside that container, choose the relevant command:

```bash
make show-action-pins
make check-action-updates
make check-workflow-tool-updates
make check-action-updates-strict
```

The first target preserves Markdown stdout without network lookups. The existing
`check-action-updates` target remains informational for checker exits 1 and 2;
both strict check targets fail on any nonzero checker exit. Make translates
recipe failures to its own nonzero status. Read the checker diagnostics to
distinguish updates from incomplete checks; Make's exit status does not preserve
the exact checker code.

The inventory mode needs no upstream lookup. The check mode needs network access
to GitHub through `git ls-remote` and uses `timeout`. It scans top-level
`.yml`/`.yaml` workflows in `.github/workflows/` and recursively finds
`action.yml`/`action.yaml` metadata under `.github/actions/`. It also parses
agentic frontmatter, reports compiler-owned manifest pins separately, groups
references by path and version comment, and reports source locations. It also
inventories workflow-tool JSON records through
`scripts/checks/workflow-validator-pins.py`. Update each record's `repository`,
`tag`, `commit` and both `sha256` platform values together, without editing
executable scripts for routine release updates. Tool-only mode verifies exact
tag/commit parity, excludes prerelease tags, and fails upstream lookup errors;
the Action-specific limitations below do not describe that stricter mode. Verify
release-asset checksums separately for every platform.

Read warnings and individual lookup results, not only Make's exit code. The
underlying checker uses these codes; they are not Make exit codes:

* `0` means all discovered pins match their latest candidate versions/commits
  and no discovery or lookup failures were recorded. Older Action tags are not
  independently verified when a newer candidate exists.
* `1` means updates were found; `2` means discovery warnings, which take
  precedence over available updates, or lookup failures. Unsupported arguments
  return `64`. Same-version Action pin differences return `1`; candidate SHAs
  prefer peeled commits for annotated tags.
* Action candidates are stable `X.Y` or `X.Y.Z` tags with an optional `v` prefix;
  prerelease, build-metadata and other suffix tags are excluded. Major-only pins
  fall back to major-only tags if no stable dotted tags exist. Candidates may
  cross major versions and do not enforce compatibility; treat the result as a
  candidate, not approval.
* YAML workflow and local Action discovery is line-based. Agentic frontmatter is
  parsed separately, and the Markdown prompt body is excluded. Local action
  references and reusable-workflow references are skipped. Files outside those
  paths, unusual quoting, and other reference forms need manual inspection.
* Agentic updates fail closed when old pins have more generated occurrences than
  planned source changes. The workflow cannot distinguish shared or expanded
  generated references and does not publish that batch.

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Confirm the requested actions and acceptable version range. Run inventory and
   check modes, inspect the script's current behavior, and search affected
   workflows and composite actions for every reference in scope. The checker can
   suggest a version from a later major line; do not treat that suggestion as
   approval to upgrade.
2. Review upstream release notes, migration instructions, and the candidate's
   `action.yml` or `action.yaml`. Verify input/output changes, Node or container
   runtime requirements, minimum runner versions, and self-hosted runner
   compatibility where relevant. A major-version upgrade requires explicit
   approval and compatibility review; ask before crossing an unspecified major
   version or changing workflow behavior or permissions.
3. Verify the full commit SHA against the intended upstream repository and exact
   release tag. For a subpath action such as `github/codeql-action/init`,
   resolve the tag from `github/codeql-action`, retaining `/init` in `uses`. Use
   `git ls-remote` with both the exact tag and its peeled ref:

   ```bash
   git ls-remote --tags https://github.com/OWNER/REPO.git \
     'refs/tags/TAG' 'refs/tags/TAG^{}'
   ```

   For an annotated tag, use the peeled commit, not the tag-object SHA. If
   needed, verify its object type through the upstream Git API. A release's
   `target_commitish` can be a branch name and is not sufficient proof of the
   release commit. Do not trust a comment or checker suggestion alone.
4. Update the immutable full 40-character commit SHA and version comment
   together at every in-scope occurrence, including composite actions such as
   `.github/actions/php-bootstrap/action.yml`. Preserve action subpaths, YAML
   anchors/aliases, inputs, conditions, permissions, and job structure unless
   compatibility requires a reviewed change. If different major lines are
   intentionally used, preserve that distinction rather than replacing every
   occurrence indiscriminately.
5. Do not replace pins with floating tags, silently grant token permissions,
   expose secrets, or change trigger trust boundaries to make an update pass.
   Treat local `./...` actions, reusable workflows, and Docker references
   according to their own contracts instead of applying action-tag rules
   blindly. Keep unrelated dependency updates outside the patch.
6. Report old and new tags/SHAs, affected workflows and composite actions,
   compatibility adjustments, checker warnings or unresolved lookups, and
   validation evidence. Do not commit, push, dispatch workflows, or open a PR
   unless requested. Use the repository PR template if a PR is requested.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

* For workflow-validator metadata updates, use the [metadata-only regression guidance](../../../scripts/README.md#github-workflow-validator).
  Preserve both platform checksums and source tag/commit verification; offline
  fixtures do not establish that real upstream assets are valid.
* Rerun inventory and check modes. Review remaining warnings and updates:
  unrelated candidates or unapproved major upgrades may remain legitimately. The
  checker compares both version labels and candidate commit SHAs, including
  same-version pin differences. Verify the intended exact tag/SHA separately
  before applying updates, especially when retaining an older version line.
* Search all in-scope references for stale pins/comments and inspect the diff
  for unintended workflow or permission changes. Confirm each new action path
  exists at the pinned commit.
* `make lint-yaml` covers `config/`, not workflow or action YAML. Run the existing
  `make lint-workflows` for Action pin or validator metadata changes. It verifies
  cached/downloaded assets before executing the validators for the current
  platform. Verify the other platform's release assets separately; neither
  source tag/commit checks nor a single-platform run verifies both binaries.
* When an authorized PR or push triggers CI, inspect relevant job results and
  logs. A scheduled-only, protected-branch, or otherwise skipped workflow is not
  validated by an unrelated green job. State which workflows were not exercised;
  local inventory and pin verification do not prove CI runtime compatibility.

For validator metadata or checker changes, run from the repository root on the
Docker host with the PHP development service running:

```bash
make lint-workflows
make test-command-output
make test-workflow-tool-updates
```

The output-contract suite includes offline metadata-only upgrade scenarios using
synthetic releases, real archives and SHA-256 checks. The standalone discovery
suite is not included in that aggregate. These fixtures verify input, cache and
failure behavior, not real upstream release provenance or native ARM64 execution.
Changed executable Python additionally requires `make lint-python` and
`make typecheck-python`; changed guidance requires `make lint-markdown` and
`make check-skills`. Run these Make targets from the same host directory and
container setup, following the [tooling validation guidance](../maintain-development-tooling/SKILL.md#validation).

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
