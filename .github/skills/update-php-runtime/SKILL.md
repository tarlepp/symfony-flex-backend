---
name: update-php-runtime
description: Update the supported PHP runtime baseline consistently across Composer, Docker, CI, and documentation.
---

# What is this?

<a id="what-is-this"></a>

Use this skill when changing the PHP version supported by the application or the
PHP runtime version used by the development, production, and CI workflows. For
Composer package updates that do not change the PHP baseline, use
[update-dependencies](../update-dependencies/SKILL.md). For PHP image tag or digest
refreshes that keep the supported PHP version unchanged, use
[update-docker-images](../update-docker-images/SKILL.md).

Follow the [shared skill guidance](../shared-guidance.md), including
[repository instructions](../../copilot-instructions.md) and [AI rules](../../../doc/AI_RULES.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Workflow](#workflow)
    * [Validation](#validation)

## Workflow [ᐞ](#table-of-contents)

<a id="workflow"></a>

1. Confirm the requested target PHP version and scope. Check the current PHP
   requirement and `config.platform.php` in the root `composer.json` and every
   `tools/*/composer.json`, along with their lockfiles and the pinned PHP image.
   A security advisory can reject the simulated Composer platform even when the
   image already uses a fixed patch. Distinguish that baseline drift from an
   image update. Ask before changing the minimum supported PHP version, crossing
   a PHP major/minor line, or widening dependency constraints when the request
   does not specify the intended compatibility policy.
2. Check package and extension compatibility for the target PHP version,
   including root and tool Composer dependencies, Symfony and PHPUnit support,
   required PHP extensions, and project PHP configuration in `Dockerfile`,
   `docker/php/php.ini`, and `docker/php/php-dev.ini`. Review upstream release
   notes and security advisories. Do not assume that changing the container
   image alone changes Composer's platform requirement.
3. Keep the runtime baseline aligned across the project:
   * Update the root and `tools/*/composer.json` PHP requirements and
     `config.platform.php` values to the approved baseline.
   * Refresh each affected lockfile with Composer in the development container.
     Do not hand-edit lockfiles or use a broad dependency update unless required
     and approved. Preserve solver metadata such as `prefer-stable`, as well as
     locked package versions and source/dist references. When regenerating locks,
     inspect the resulting metadata against the original; use Composer's
     `--prefer-stable` when needed to preserve an existing stable preference.
   * When changing the image for a same-minor patch, inspect
     `scripts/sync-composer-php.sh` and use the existing `make sync-composer-php`
     entry point with a readable previous Dockerfile inside the container. The
     script can leave partial changes on failure and checks package versions and
     references, not all solver metadata. Review the complete diff. If the image
     tag is unchanged, the script validates the baseline and fails on drift; it
     does not repair the manifests. Resolve approved drift with scoped Composer
     commands instead of supplying a fabricated previous image version.
   * Preserve the different purposes of version fields: `require.php` defines
     the supported constraint, `config.platform.php` simulates the Composer
     platform, and the PHP image uses a concrete patch tag shared by local
     development and CI.
   * If the approved runtime target differs from the pinned image, update the
     PHP base image tag and digest in `Dockerfile`, following
     [update-docker-images](../update-docker-images/SKILL.md) for multi-platform
     digest resolution and pin verification. Do not refresh an already matching
     image solely to repair Composer baseline drift.
   * Review `.github/actions/php-bootstrap/action.yml` and
     `docker/ci-compose.yaml`. CI uses the Compose development image rather than
     selecting a separate runner PHP version; keep that shared runtime.
   * Search documentation and automation for explicit PHP-version statements,
     including `doc/DEVELOPMENT.md` and `doc/INSTALLATION_WITHOUT_DOCKER.md`;
     update statements that describe the supported baseline. Avoid copying
     version numbers into documents that can link to the Composer source of
     truth instead.
4. Review the full diff for accidental dependency changes, lockfile churn,
   inconsistent platform values, and outdated examples. Keep a baseline
   migration coherent across root, tools, runtime image, CI, and documentation;
   do not mechanically apply the tool-first commit sequence for unrelated
   Composer updates when it would leave PHP platform definitions inconsistent.
5. Do not recreate running services, remove volumes, deploy images, or change
   production data as part of validation without explicit approval.

## Validation [ᐞ](#table-of-contents)

<a id="validation"></a>

* Run `make composer-validate` for the root Composer manifest and
  `composer validate --no-check-version` in every changed tool manifest
  directory. Confirm each lockfile is consistent with its manifest.
* Run `make check-security` when Composer dependencies or the simulated PHP
  platform change, plus relevant static-analysis and application test checks.
  Distinguish a passing advisory constraint check from an optional installed
  dependency scanner that was skipped. Check affected tool lockfiles separately
  when the selected security check does not cover them. Use `make run-tests-php`
  to reproduce CI's application test runner.
* When the image is unchanged, run the synchronization guard against the current
  Dockerfile to verify all Composer baselines and lockfiles. Report any drift
  rather than treating the guard as an automatic repair. From the repository
  root on the Docker host with the PHP development service running:

  ```bash
  make sync-composer-php OLD_DOCKERFILE=/app/Dockerfile
  ```

* When the PHP base image changes, run `make docker-image-verify-pins`, validate
  affected Compose files with `docker compose config --quiet`, and build both
  PHP `development` and `production` targets. Follow [update-docker-images](../update-docker-images/SKILL.md)
  for platform, tag/digest parity, and build details.
* Report unavailable platform builds or other validation blockers explicitly.

---

[Back to previous](../README.md)

[Back to main README.md](../../../README.md)
