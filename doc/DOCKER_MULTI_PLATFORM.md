# What is this?

<a id="what-is-this"></a>

This document explains how Docker base images are pinned in this project so that
the same `Dockerfile` works on multiple CPU architectures (for example
`linux/amd64` / x86-64 and `linux/arm64` / Apple Silicon, AWS Graviton,
Raspberry Pi 64-bit).

It also describes how to update those pins and how to build multi-platform
images.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Background](#background)
      * [Tags, image indexes and platform manifests](#tags-image-indexes-and-platform-manifests)
      * [Why the digest matters](#why-the-digest-matters)
    * [Pinned base images](#pinned-base-images)
    * [PHP build targets](#php-build-targets)
    * [Development toolchain versions and checksums](#development-toolchain-versions-and-checksums)
    * [Running production locally](#running-production-locally)
    * [Make commands](#make-commands)
    * [How to update a base image pin](#how-to-update-a-base-image-pin)
      * [Step 1: Choose the new tag](#step-1-choose-the-new-tag)
      * [Step 2: Get the multi-platform index digest](#step-2-get-the-multi-platform-index-digest)
      * [Step 3: Update the Dockerfiles](#step-3-update-the-dockerfiles)
      * [Step 4: Verify the pins](#step-4-verify-the-pins)
      * [Automatic update coverage](#automatic-update-coverage)
      * [Continuous integration](#continuous-integration)
    * [Building multi-platform images](#building-multi-platform-images)
      * [Local development](#local-development)
      * [Building for another platform](#building-for-another-platform)
      * [Building and publishing a multi-platform image](#building-and-publishing-a-multi-platform-image)
    * [Things to keep platform independent](#things-to-keep-platform-independent)
    * [Troubleshooting](#troubleshooting)
    * [Useful resources](#useful-resources)

## Background [ᐞ](#table-of-contents)

<a id="background"></a>

### Tags, image indexes and platform manifests [ᐞ](#table-of-contents)

<a id="tags-image-indexes-and-platform-manifests"></a>

A multi-platform image reference such as `php:8.5.13-fpm-trixie` points to an
**image index** (OCI `application/vnd.oci.image.index.v1+json`, or the older
Docker `application/vnd.docker.distribution.manifest.list.v2+json`). The index
lists one **image manifest** per platform:

```text
php:8.5.13-fpm-trixie
└── image index        sha256:7fd2766b...   <-- pin this one
    ├── linux/amd64    sha256:9583ff1e...
    ├── linux/arm64/v8 sha256:58405d3f...
    ├── linux/arm/v7   sha256:29dc32d8...
    ├── linux/386      sha256:4aa1fea7...
    └── linux/ppc64le  sha256:00ce0b35...
```

When Docker pulls an index, it picks the manifest that matches the platform of
the build (or the `--platform` that was requested).

### Why the digest matters [ᐞ](#table-of-contents)

<a id="why-the-digest-matters"></a>

The project pins base images with `tag@sha256:digest` for reproducible and
supply-chain safe builds. When both tag and digest are present, Docker uses
**only the digest**.

* If the digest is the **image index** digest, every supported platform works
  and Docker selects the correct architecture automatically.
* If the digest is a **single platform manifest** digest (for example the
  `linux/amd64` one), every build uses that architecture. On an ARM machine this
  either fails or runs slowly under emulation.

A common way to end up with a single platform digest is copying the digest shown
for one `OS/ARCH` row on the Docker Hub tag page, or reading it from an already
pulled local image. Always use the index digest.

## Pinned base images [ᐞ](#table-of-contents)

<a id="pinned-base-images"></a>

These files contain pinned base images:

* `Dockerfile` - shared PHP base for development and production targets
  (`php:*-fpm-trixie`)
* `docker/nginx/Dockerfile` - shared production and development nginx image
* `docker/mariadb/Dockerfile` - MariaDB image

The shared nginx image includes the production `nginx.conf` by default. For
development, `compose.yaml` mounts `nginx-dev.conf` over the image's default
configuration and mounts the local TLS certificates. No separate nginx
Dockerfile or build arguments are needed.

The root Dockerfile declares all external images together at the top as
`php-upstream`, `extension-installer-upstream`, and `composer-upstream`. Each
tag and multi-platform digest appears once. Both `maintenance` and `base`
inherit `php-upstream`; tool copies use the other named stages via
`COPY --from`. Keep those references as stage names rather than repeating
external image pins. Existing image discovery and pin-update commands inspect
the external `FROM` declarations.

The PHP extension installer and Composer are also pinned to multi-platform index
digests. Images in `compose.yaml` use plain tags. Plain tags always resolve to
the image index, so they are multi-platform as long as the upstream image
publishes several platforms.

## PHP build targets [ᐞ](#table-of-contents)

<a id="php-build-targets"></a>

The root `Dockerfile` has a shared `base` stage for two application targets:

* `development` includes Xdebug, the host-mapped `dev` user, Bash/Fish
  completions, editors, ShellCheck, Python helpers and Node.js via nvm. It uses
  `php-dev.ini`, `www-dev.conf` and `docker-entrypoint-dev.sh`, which installs
  development dependencies when the container starts.
* `production` uses `php.ini`, `www.conf` and `docker-entrypoint.sh`, sets
  `APP_ENV=prod` / `APP_DEBUG=0`, installs optimized Composer dependencies
  without dev packages and audits them during the build. Development-only tools
  and Xdebug are not inherited.

The independent `maintenance` target uses the same pinned upstream PHP image
with Composer, jq, Make and Python for Docker maintenance and helper regression
tests. It avoids application extensions and the development toolchain. The
Docker update workflow selects it explicitly through the existing CI bootstrap
and idle Compose PHP service; it is not an application runtime.

To build it without restarting services, run from the repository root on the
Docker host:

```bash
docker build --target maintenance -t symfony-flex-backend:maintenance .
```

Production is the last stage and therefore the default for `docker build .`.
Docker Compose selects `development` explicitly, including when used by Dev
Containers. Both targets inherit the same PHP extensions, Composer version,
security updates, working directory and PHP-FPM port from `base`.

Both application targets apply targeted security updates to installed Debian
packages in their own stages using `apt-get install --only-upgrade`. The
Dockerfile is the source of truth for the current package list; the available
distribution candidate is selected rather than a fixed package version.

Keep future CVE fixes scoped to the packages identified by the current finding
and necessary dependencies; do not replace targeted updates with a blanket
`apt-get upgrade`. Verify the installed version against the advisory and inspect
the package-manager changes and final image scan for unrelated churn. Updating
image headers does not patch the Docker host's kernel.

CI bypasses the `production` stage cache, including this targeted update and the
Composer install/audit, so cached shared-base packages can still receive the
specified fix. Development applies the same targeted fix after source copies:
source changes invalidate that step even when the earlier tool-setup upgrade is
cached. Development's existing tool-setup upgrade is unchanged. For a refresh
without source changes, bypass the affected stage cache explicitly; an ordinary
cached rebuild does not discover newly published package fixes. Neither
operation updates pinned upstream image digests.

To apply the targeted production update locally without restarting shared
services, run from the repository root on the Docker host:

```bash
docker buildx build --load --no-cache-filter production \
  --target production -t symfony-flex-backend:prod .
docker buildx build --load --no-cache-filter development \
  --target development -t symfony-flex-backend:dev .
```

```bash
docker build --target production -t symfony-flex-backend:prod .
docker build --target development \
  --build-arg HOST_UID="$(id -u)" --build-arg HOST_GID="$(id -g)" \
  -t symfony-flex-backend:dev .
```

`HOST_UID` and `HOST_GID` default to `1000` and only configure the development
user. Existing checkouts should rebuild the PHP image after switching to the
unified Dockerfile (`make daemon-build` or `make start-build`).

## Development toolchain versions and checksums [ᐞ](#table-of-contents)

<a id="development-toolchain-versions-and-checksums"></a>

The root `Dockerfile` groups the Node toolchain defaults above the external
image declarations:

* `NVM_VERSION` selects the nvm release.
* `NVM_INSTALLER_SHA256` pins the downloaded nvm installer script.
* `NODE_VERSION` selects the Node.js release installed through nvm.
* `PNPM_VERSION` selects the development package manager.

The development image uses pnpm instead of npm/npx. npm bootstraps pnpm during
the build and is then removed, including its vulnerable bundled tar dependency.
Use `pnpm add`, `pnpm add --global`, and `pnpm dlx` for package installation and
one-off tools. `make lint-markdown` uses pnpm dlx; Node remains available in Bash,
Fish, and noninteractive container commands. Rebuild the development image to
apply this change; existing running containers retain their previous tooling.

These are build arguments, not image references. Only `development` imports
them; `maintenance` and `production` do not install nvm or Node. Override them
with `docker build --build-arg`, or edit the defaults for repository-wide
updates. Runtime environment changes do not reinstall either tool. See the
[Node toolchain build instructions](../docker/README.md#node-toolchain-build-arguments)
for a complete host-side command that builds without restarting services.

When updating nvm, update its version and installer checksum together after
verifying the intended upstream release. The build downloads the installer to a
file, checks its SHA-256 checksum, and executes it only if the check passes.
This checksum identifies the script bytes, not a Docker image index, and is
architecture independent. Node uses nvm's built-in download checksum
verification; it does not use a Docker image digest. Checksums do not
authenticate a release through signatures.

The Docker image discovery, update, and pin-verification commands described
below inspect external image references, not these toolchain arguments. They do
not discover nvm/Node updates or refresh the installer checksum. After a
toolchain change, build the development target and confirm the installed
versions before recreating any shared service.

## Running production locally [ᐞ](#table-of-contents)

<a id="running-production-locally"></a>

Use Docker Compose **2.24.4 or newer** (the override uses `!override` to replace
development mounts and ports):

```bash
make stop
make daemon-prod
```

`make daemon-prod` builds the production image and starts the existing local
stack in the background, waiting for it to become ready. `make start-prod`
builds and starts the same stack in the foreground with logs attached. Stop the
existing stack first; development and local production cannot run together
because they share container names, ports and the MariaDB volume.

Open **<http://localhost:8001>**. This mode uses the production nginx
configuration: local HTTPS on port `8000` and the development nginx status route
are not enabled. Adminer and Dozzle are disabled by default, and neither they
nor MariaDB publish host ports in this mode. This is a local production-mode
check, not a hardened deployment configuration.

When Docker runs inside a VM using NAT, forward host TCP port `8001` to guest
TCP port `8001`, then use <http://localhost:8001> on the host.

The override `compose.prod.yaml` selects the `production` PHP target, forces
`APP_ENV=prod` / `APP_DEBUG=0`, removes development source/configuration mounts,
and mounts `secrets/application.json` read-only. Configure that file for the
local MariaDB service (`mariadb:3306`) before starting. The existing production
entrypoint generates JWT keys and runs migrations against the **same database
used by development**; back up important data first. Generated keys live in the
container, not the host checkout, so recreating the container invalidates
previously issued tokens.

PHP replaces the contents of its named application volume for nginx on each
startup, including removing obsolete files and dotfiles from earlier builds.
Database readiness gates PHP startup, and nginx waits until PHP-FPM is accepting
connections after initialization. No host source tree or development PHP
configuration is mounted. Code changes require another production build. The
production PHP image uses a separate tag so switching modes cannot accidentally
reuse it as the development image.

The production entrypoint grants PHP-FPM ownership of `/app/var` rather than
changing permissions on the entire application, preserving the read-only
configuration mount.

Use `make logs` and `make stop` in either mode. For direct Compose commands in
production mode, include both files:

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec php bin/console about
```

Switch back to development without deleting database volumes:

```bash
make stop
make daemon
```

## Make commands [ᐞ](#table-of-contents)

<a id="make-commands"></a>

The commands in this document are wrapped as Make targets backed by
`scripts/docker/docker-images.sh`. They use Docker on the host machine, so run them
from the host, not inside the `php` container. They require Docker with the
`buildx` plugin (included in Docker Desktop and current Docker Engine packages)
and `jq`. The read-only update checker additionally requires `curl`.

* `make docker-image-digest` - show multi-platform index digest for image (asks
  `IMAGE`)
* `make docker-image-check-updates` - report newer stable Docker Hub and GHCR versions
  for external Dockerfile images, including `COPY --from` tools; optionally set
  `IMAGE` to check a single image
* `make docker-image-verify-pins` - verify that PHP, nginx and MariaDB base
  image pins are multi-platform and match their tags
* `make docker-image-check-updates-advisory` - report confirmed updates without
  failing; lookup and pin-validation errors still fail; optionally set `IMAGE`
* `make docker-check-php-minor` - check the next PHP minor using a temporary
  development image without preparing changes or rewriting tracked files
* `make docker-image-update-pins` - apply minor/patch updates within the current
  major version and refresh existing Dockerfile digest pins
* `make docker-builder-platforms` - show platforms supported by the buildx
  builder
* `make docker-setup-qemu` - install QEMU emulators (asks `PLATFORMS`)
* `make docker-build-platform` - build image for a single platform (asks
  `PLATFORM`, `DOCKERFILE`, `TARGET`, `TAG`)
* `make docker-build-multi-platform` - build and push a multi-platform image
  (asks `PLATFORMS`, `DOCKERFILE`, `TARGET`, `TAG`, `BUILDER`)

Builder output aligns values and explains each field. Platforms are reported for
the first builder node, not necessarily every node. Headings and field labels use
color on terminals by default; redirected output stays plain. Set `COLOR=always`
to force color, or `COLOR=never` or a nonempty `NO_COLOR` to disable it.

Missing values are asked interactively, and the suggested default is shown in
brackets. Values can also be given as Make variables to skip the questions:

```bash
make docker-image-digest IMAGE=php:8.5.13-fpm-trixie
```

In a non-interactive shell (for example CI), required values without defaults
must be given as variables. Commands that push images or run privileged
containers always ask for confirmation.

## How to update a base image pin [ᐞ](#table-of-contents)

<a id="how-to-update-a-base-image-pin"></a>

### Step 1: Choose the new tag [ᐞ](#table-of-contents)

<a id="step-1-choose-the-new-tag"></a>

Check available versions from Docker Hub and GHCR:

```bash
make docker-image-check-updates
make docker-image-check-updates IMAGE=php:8.5.13-fpm-trixie
```

The checker requires `curl`, `jq` and Docker with buildx. It checks full stable
semantic-version tags, including major upgrades, preserving the current variant
(for example `-fpm-trixie`). It follows all tag pages and compares versions
numerically, not by publication date. Floating and prerelease tags are skipped
with a diagnostic; registries other than Docker Hub and GHCR are unsupported.
GHCR tag discovery supports public images using an anonymous pull token. Results
are grouped by source Dockerfile. Shared images appear in each relevant group
but are checked only once. Dockerfile headings use `./` paths relative to the
project root. Each update includes a copyable `tag@sha256:digest` reference and
its supported platforms, verified by inspecting the resolved digest as an index
with at least two distinct runnable platforms. A newer index with no runnable
platforms is skipped with a warning; failed digest lookups, single-platform
manifests and indexes with only one runnable platform fail explicitly. It reports
updates without modifying files or checking upgrade compatibility. It does not
check whether an existing `tag@digest` pin still matches its tag;
`make docker-image-verify-pins` performs that check for the repository's base
images. The update checker exits `0` only when there are no updates or errors
(explicit skips are allowed). Available updates or lookup errors exit `1`;
missing tools exit `69`. All images are checked before reporting failure, so the
command can be used as a CI gate. Make also fails, but does not preserve the
script's exact non-zero exit code.

For advisory maintenance checks, run from the repository root on the Docker
host:

```bash
make docker-image-check-updates-advisory
```

This mode returns `0` for confirmed updates, retaining yellow diagnostics and
adding GitHub warning annotations and a maintenance summary in Actions. Lookup
and other update-pin validation errors still return nonzero, including when other
images have confirmed updates. Empty candidate indexes are skipped in both
modes, but digest inspection, pin updates and pin verification remain strict.
The default script and Make policy remain strict for available updates; unknown
update-check options return `64`.

Review compatibility before choosing the new tag, especially for major upgrades.
Use the following steps to inspect and update its digest.

### Step 2: Get the multi-platform index digest [ᐞ](#table-of-contents)

<a id="step-2-get-the-multi-platform-index-digest"></a>

```bash
make docker-image-digest
```

The command asks the image name and prints the media type, index digest,
supported platforms, the `FROM` line to use, and the current `FROM` lines that
use the same image. Digest labels follow the shared color policy; the `FROM`
line remains uncolored for copying, and redirected output is plain by default:

```text
Image name and tag (e.g. php:8.5.13-fpm-trixie): php:8.5.13-fpm-trixie
[RUN] Inspecting php:8.5.13-fpm-trixie

  Media type: application/vnd.oci.image.index.v1+json
  Digest:     sha256:7fd2766bd3bb6efcfb49591e4bf014e123c18f01149093bd508525c6bdf0cf9f
  Platforms:  linux/386 linux/amd64 linux/arm/v5 linux/arm/v7 linux/arm64/v8 linux/ppc64le linux/riscv64 linux/s390x

  Pin reference:

      FROM php:8.5.13-fpm-trixie@sha256:7fd2766bd3bb6efcfb49591e4bf014e123c18f01149093bd508525c6bdf0cf9f

  Dockerfile:6:FROM php:8.5.13-fpm-bookworm@sha256:bad1d3498eaa489efe88c1d532e47e2f4111304c3f0b19fbc428842c39ec155c AS php-upstream

  [INFO] Lines above use the same image; update those to the new pin reference

[OK] Inspected php:8.5.13-fpm-trixie; multi-platform pin reference shown above
```

The media type **must** be an index (`...image.index...` or
`...manifest.list...`) containing at least two distinct runnable platforms.
Attestation manifests, unknown or missing platforms, and duplicate platform
entries do not count. A single-platform manifest, empty index, or index with
only one runnable platform prints a warning and exits with code `1`, without
printing a pin reference.

An upstream tag can temporarily resolve to an empty index while images are being
published. Wait for the platform images or choose another available tag. Resolve
the tag again before pinning: an empty index digest stays empty even after the
tag points to a populated index.

Manual equivalent:

```bash
docker buildx imagetools inspect php:8.5.13-fpm-trixie \
  --format '{{.Manifest.MediaType}} {{.Manifest.Digest}}'
```

### Step 3: Update the Dockerfiles [ᐞ](#table-of-contents)

<a id="step-3-update-the-dockerfiles"></a>

Replace the `FROM` lines listed by the previous command with the printed pin
reference. PHP has a single pin in the `php-upstream` stage of `Dockerfile`, so
maintenance, development, and production automatically use the same reference.
Update installer and Composer pins in their adjacent upstream stages. For
example, the PHP declaration has this form:

```dockerfile
FROM php:8.5.13-fpm-trixie@sha256:7fd2766bd3bb6efcfb49591e4bf014e123c18f01149093bd508525c6bdf0cf9f AS php-upstream
```

For nginx, update `docker/nginx/Dockerfile`.

### Step 4: Verify the pins [ᐞ](#table-of-contents)

<a id="step-4-verify-the-pins"></a>

```bash
make docker-image-verify-pins
```

This checks external `FROM` and `COPY --from` images and shows the result per
file and instruction line, followed by a summary. For tagged digest pins, it
verifies that the current tag resolves to the pinned digest and that the pinned
digest is a multi-platform index. A tag that has moved since the pin was
recorded fails verification.

It checks every external `FROM` and `COPY --from` image in these files:

* `Dockerfile` - shared PHP base, PHP extension installer and Composer
* `docker/nginx/Dockerfile` - shared nginx image
* `docker/mariadb/Dockerfile` - MariaDB image

The output groups each image and its checks beneath its Dockerfile. Separate
image entries make multiple pins in the same file easier to distinguish; the
closing summary reports one result per file. Console paths use the `./` prefix
to identify them as repository-relative files. GitHub annotations and job
summary details still identify the individual instruction lines.

Statuses for each external image reference:

* `OK` - pinned to a multi-platform index digest; supported platforms are
  listed.
* `WARN` - not pinned with a digest. Tags resolve to the index, so this is
  multi-platform if the upstream image is, but it is not reproducible; or pinned
  by digest without an explicit tag, so tag/digest parity cannot be checked.
* `FAIL` - pinned to a single platform manifest, an index with fewer than two
  distinct runnable platforms, a tag that no longer resolves to the pinned
  digest, or the image/tag could not be inspected. Choose an available
  multi-platform image using `make docker-image-digest` and update the
  Dockerfile's tag and digest together.

References to earlier build stages (`FROM base AS final` and `COPY --from=base`)
and numeric copy stages (`COPY --from=0`) are skipped, as is `FROM scratch`.
Backslash-continued instructions are supported; annotations point to the
instruction's first line.

No production/development file comparison is needed: both PHP targets inherit
the same `base` stage, and nginx also uses one shared Dockerfile.

Warnings do not fail the command; it exits with code `1` if any check fails. Use
`make docker-image-digest` to check any other image.

### Automatic update coverage [ᐞ](#table-of-contents)

<a id="automatic-update-coverage"></a>

The routine maintenance PR and the read-only core CI update check have different
scopes. Review the current references in the repository as well as the reports:

* **Dockerfile tagged digest pins:** The updater covers external `FROM` and
  `COPY --from` references in `Dockerfile` and `docker/*/Dockerfile*`. It selects
  stable same-major versions, preserves variants and existing runnable platforms,
  and keeps PHP on its current minor. Core CI reports newer stable Docker Hub
  and GHCR versions, including majors. Pin verification covers the root, nginx
  and MariaDB Dockerfiles.
* **Composer PHP settings:** Root and tool requirements, platform settings and
  lockfiles are synchronized when the PHP tag changes. Otherwise the workflow
  verifies them and fails on drift. Review the PR changes; the separate PHP
  minor readiness job can prepare a migration PR.
* **MariaDB settings:** Doctrine's server version and the core CI MariaDB
  service pin are synchronized with the MariaDB Dockerfile, even on unchanged
  tags. Major upgrades are not automatic; review database compatibility and
  persistent-volume implications.
* **Unpinned Dockerfile images:** The updater reports and leaves these unchanged.
  Pinning policy and updates require manual review; pin verification can warn
  without failing.
* **Dockerfile frontend:** The `# syntax` directive is not covered by the image
  updater or pin verifier. Review upstream releases and compatibility manually.
* **Dozzle and Adminer:** The unpinned, unversioned Compose references are not
  updated, and the workflow does not refresh running containers. Review upstream
  releases and deployment requirements manually.
* **Other references:** Other Compose images, Dev Container images/features and
  workflow job/service images are not generally updated; core CI's MariaDB
  service is the exception above. Inspect these separately. Images built locally
  by Compose are not registry pins.

For eligible tagged digest pins with non-semantic or floating tags, the routine
updater refreshes the digest without selecting a new version; the read-only
version checker skips floating and prerelease tags. The version checker supports
Docker Hub and public GHCR images, not arbitrary registries. A successful check
or no-change PR does not establish that excluded references are current. Do not
change their pinning policy or recreate services without separate approval.

To inspect the current frontend declaration and Compose image references from
the repository root on the Docker host without changing files or services:

```bash
sed -n '1p' Dockerfile
docker compose config --images
```

Inspect upstream release notes and platforms for any intended manual change. For
multi-platform candidates, use `make docker-image-digest IMAGE=<image>:<tag>` as
described above; this helper requires a multi-platform index and is not a
universal validator for single-platform images. Review compatibility and select
validation for the affected image and its consumers before proposing a change.

### Continuous integration [ᐞ](#table-of-contents)

<a id="continuous-integration"></a>

For PR-based maintenance, **Update Docker image pins** runs daily at 04:17 and
16:17 UTC against `master` after the workflow is merged there. Manual runs remain
available for a selected branch. It updates existing tagged digest pins in
external `FROM` and `COPY --from` references, preserving the major version,
exact variant and existing platforms. Tags without full stable semantic versions
receive digest refreshes only. Official PHP images stay on their current minor
line in the routine PR; PHP minor PRs require review. All registry lookups must
succeed before files are changed; unpinned references are reported and left
untouched. It creates or updates a PR against the branch selected for the run,
or reports no changes without opening a new PR. Core CI's separate **Check
Docker image versions** job reports newer major versions in its run summary with
verified pins and supported platforms. It runs daily and on manual core CI runs;
reporting failures do not block the independent automatic updater. Those major
upgrades are for manual review only, not automatic PR changes. An empty
automatic update diff can still have major upgrades available. See the
[workflow guide](GITHUB_WORKFLOWS.md#security-and-maintenance-workflows) for dispatch,
repository permissions and CI-triggering token setup.

If core CI fails on an open, same-repository bot-generated image-update or
PHP-minor PR targeting the default branch, the updater re-runs the matching
maintenance flow from trusted default-branch code and refreshes that PR. It uses
workflow and PR metadata only; it does not check out or execute PR code.

The same maintenance run has a separate PHP minor readiness job. It reports
blockers or opens a separate migration PR if the candidate is ready and PR
credentials are configured. The routine updater waits for its report, but a
failed readiness check does not block unrelated updates. Actions highlights
blockers; both reports keep full error evidence collapsed by default. With
confirmed Composer platform or extension compiler blockers, the workflow tracks
an open issue per base branch and PHP minor/variant and links it from the
eventual migration PR. GitHub closes the issue only when the PR reaches the
default branch. See the [workflow guide](GITHUB_WORKFLOWS.md#security-and-maintenance-workflows)
for details. With Docker, buildx, `jq` and `curl`, run the read-only check from
the repository root on the Docker host:

```bash
make docker-check-php-minor
```

The check builds a temporary development image only when there is a candidate.
It uses a unique local image tag and removes that image afterward; Docker build
cache may remain. It never starts or recreates shared services.

It checks the existing lockfiles against the real PHP runtime, not Composer's
simulated `config.platform.php`. An unavailable candidate or compatibility
blocker is advisory; registry and incomplete check errors exit nonzero. A
passing result is a signal to prepare a migration PR, not to skip normal CI. The
workflow uses `--prepare` to update the PHP pin and Composer metadata in its
checkout before submitting the PR.

To apply the image pin changes locally, run from the repository root on the
Docker host, review the diff, then verify the pins:

```bash
make docker-image-update-pins
git diff -- Dockerfile 'docker/*/Dockerfile*'
make docker-image-verify-pins
```

This changes Dockerfiles only; the Actions workflow also synchronizes the root
and tool Composer manifests and lockfiles when the PHP tag changes. If the tag
is unchanged, it validates those baselines and lockfiles, failing on drift for
manual review. It synchronizes Doctrine's `server_version` and the CI MariaDB
service tag and digest with the MariaDB Dockerfile even when its tag is
unchanged. For manual PHP updates, follow [Composer PHP platform guidance](DEVELOPMENT.md#composer-php-platform).
The command does not commit, push, build images or recreate services. Review
upgrade compatibility and run affected image builds and application checks
before merging. Registry or pin-validation failures return nonzero; unlike the
read-only checker, available updates are applied and return zero.

The `Check Docker image versions` job (`docker-image-check-updates` in
`.github/workflows/main.yml`) starts alongside linting on the workflow's push,
pull request, scheduled and manual runs. It is one of the two periodic jobs that
run on the daily schedule, together with `security-check`. It runs
`make test-docker-images` inside the PHP development container and invokes the
[image helper](../scripts/docker/docker-images.sh) in advisory mode on the Docker
host. To reproduce the version check locally, use
`make docker-image-check-updates-advisory` from the repository root on the Docker
host.

The `ci-summary` prerequisite gate requires this job to succeed. Confirmed
updates alone are advisory on every event; lookup, pin-validation and regression
errors still fail the gate. Tests and Docker builds run independently after
change detection. The final `ci-result` gate still requires the prerequisite
gate, analyzers, tests and both image builds, with skips accepted only for the
documented schedule and Markdown-only PR cases. It is the check that branch
protection requires (see [REQUIRED_CHECKS.md](REQUIRED_CHECKS.md)). Explicitly skipped
tags remain non-failing.

For authenticated registry requests, configure both `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` repository secrets; use a read-only Docker Hub access token.
Without either secret (including fork pull requests), the job reports that it is
using anonymous requests. Configuring only one secret fails explicitly.
Credentials are passed through environment variables and `--password-stdin`; the
job logs out even if the check fails. No secrets are required for the core check
to run, but anonymous rate limits can still fail it.

Pin verification also runs in GitHub Actions in the
`Verify Docker base image pins (multi-platform)` job (`docker-image-verify-pins`
in `.github/workflows/main.yml`). The job has no dependencies, so it starts
immediately in parallel with the first lint and security jobs. It is a
prerequisite of the `ci-summary` gate, which the test job and the
`Build application Docker image` job depend on, so a pull request that pins a
single platform digest fails fast, before tests are run or the image is built.

CI builds and scans both PHP targets on pull requests and `master` pushes. The
daily vulnerability scan (`vulnerability-scan.yml`) builds and scans both the
`development` and `production` targets with the same Trivy threshold. Before
enforcing the threshold it also uploads a SARIF report for each target to code
scanning, so findings stay visible in the Security tab.

The job runs `make docker-image-verify-pins` directly on the runner, which
already has Docker with `buildx` and `jq` installed. It uses read-only
permissions and a shallow checkout without persisted credentials.

When running in GitHub Actions, the command also:

* Adds error and warning annotations to the failing `FROM` or `COPY` lines, so
  problems are shown directly in the pull request "Files changed" view.
* Writes a result summary with per-file and per-image tables to the job summary
  page.

Transient registry errors (for example Docker Hub `429 Too Many Requests`,
timeouts and server errors) are retried twice with a short delay, both in CI and
locally. This includes update digest lookups and raw manifest inspection, with
delays of 10 and 20 seconds. Persistent throttling still fails the check;
retries do not bypass Docker Hub quotas. Authenticate with
`docker login docker.io` or wait for the limit to reset before retrying. Retry
progress streams to stderr every five seconds, showing the next attempt number
and remaining delay. For rate limits, each countdown includes a reminder to stop
with `Ctrl+C` and authenticate before rerunning the command.

## Building multi-platform images [ᐞ](#table-of-contents)

<a id="building-multi-platform-images"></a>

### Local development [ᐞ](#table-of-contents)

<a id="local-development"></a>

Nothing special is needed. `make start` / `make daemon` build the images with
Docker Compose, which selects the `development` target and builds for the
platform of the host machine. With index digests this means a native
`linux/arm64` image on Apple Silicon and a native `linux/amd64` image on x86-64
machines.

### Building for another platform [ᐞ](#table-of-contents)

<a id="building-for-another-platform"></a>

To build for an architecture that differs from the host, the builder needs
either a native node for that architecture or QEMU emulation. Check which
platforms your builder supports:

```bash
make docker-builder-platforms
```

If the needed platform is missing, install QEMU emulators (Docker Desktop
already includes them). The command asks which emulators to install (default
`arm64,amd64`) and asks for confirmation, because it runs the privileged
`tonistiigi/binfmt` container:

```bash
make docker-setup-qemu
```

Then build for a specific platform:

```bash
make docker-build-platform
```

The command asks the target platform (default `linux/arm64`), the Dockerfile
(default `Dockerfile`), build target (default `production`) and image tag
(default based on platform, for example `symfony-flex-backend:arm64`), builds
the image and loads it into the local Docker image store. The build context is
the directory of the selected Dockerfile, and `HOST_UID` / `HOST_GID` build
arguments are passed automatically when the Dockerfile declares them.

Non-interactive example:

```bash
make docker-build-platform PLATFORM=linux/arm64 DOCKERFILE=Dockerfile TARGET=production TAG=symfony-flex-backend:arm64
```

Use `TARGET=development` to build the development image instead. For other
multi-stage Dockerfiles the target defaults to the final stage. If that stage is
unnamed, the helper does not prompt for a target and lets Docker select the
final stage. Named intermediate stages can still be selected explicitly with
`TARGET`. Single-stage Dockerfiles without a named stage do not prompt for a
target.

Note that emulated builds are considerably slower than native builds, because
PHP extensions are compiled during the build.

### Building and publishing a multi-platform image [ᐞ](#table-of-contents)

<a id="building-and-publishing-a-multi-platform-image"></a>

The classic Docker image store cannot hold multi-platform images, so the image
is built with a `docker-container` builder and pushed directly to a registry:

```bash
make docker-build-multi-platform
```

The command asks the target platforms (default `linux/amd64,linux/arm64`), the
Dockerfile, build target, image tag including registry (for example
`registry.example.com/symfony-flex-backend:latest`) and the builder name
(default `multi-platform`). After confirmation, it creates the builder if it
does not exist yet and builds and pushes the image. Your default builder is not
changed. Log in to the registry first with `docker login`.

Alternatively, enable the [containerd image store](https://docs.docker.com/engine/storage/containerd/)
to be able to `--load` multi-platform images locally.

In GitHub Actions, the same can be done with the `docker/setup-qemu-action`,
`docker/setup-buildx-action` and `docker/build-push-action` actions (remember to
pin them to commit SHAs, see [GitHub Actions update guide](ACTIONS_UPDATE.md)).

## Things to keep platform independent [ᐞ](#table-of-contents)

<a id="things-to-keep-platform-independent"></a>

When changing the Dockerfiles, keep them architecture neutral:

* Pin base images with the image index digest, never a platform digest.
* Do not hardcode architecture specific download URLs (`amd64`, `x86_64`,
  `linux-x64`, ...). If a binary must be downloaded, use the predefined
  `TARGETARCH` / `TARGETPLATFORM` build arguments to choose the right one.
* Prefer distribution packages (`apt-get`, `apk`), `install-php-extensions` and
  installers like `nvm`, which detect the architecture automatically.
* Do not add `platform:` to services in `compose.yaml` unless a specific
  architecture is really required.

## Troubleshooting [ᐞ](#table-of-contents)

<a id="troubleshooting"></a>

`The requested image's platform (linux/amd64) does not match the detected host
platform (linux/arm64/v8)` or `exec format error`:

* A base image is pinned to a single platform digest. Run
  `make docker-image-verify-pins` and replace the failing digest with the index
  digest from `make docker-image-digest`.

`no match for platform in manifest`:

* The upstream image does not publish that platform. Check supported platforms
  with `make docker-image-digest`.

`toomanyrequests: You have reached your unauthenticated pull rate limit`:

* Docker Hub limits anonymous registry requests. Log in with `docker login` or
  wait for the limit to reset.
* For CI, authenticate to Docker Hub before running the checker, using
  credentials stored in CI secrets. The script uses Docker's existing
  credentials; it never logs in automatically. Authentication can help with
  anonymous quotas but does not guarantee protection from all rate limits.

Build works on x86-64 but fails on ARM in a `RUN` step:

* Some package, repository or downloaded binary is not available for that
  architecture. Check the failing step for architecture specific assumptions.

## Useful resources [ᐞ](#table-of-contents)

<a id="useful-resources"></a>

* [Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/)
* [docker buildx imagetools](https://docs.docker.com/reference/cli/docker/buildx/imagetools/)
* [OCI image index specification](https://github.com/opencontainers/image-spec/blob/main/image-index.md)
* [Official PHP image](https://hub.docker.com/_/php)

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
