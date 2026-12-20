# What is this?

<a id="what-is-this"></a>

This project includes a Dev Container definition in `.devcontainer/`.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [What it uses](#what-it-uses)
    * [How to use](#how-to-use)
    * [Python tooling](#python-tooling)
    * [UID/GID mapping](#uidgid-mapping)
    * [Services started by default](#services-started-by-default)
    * [Port mappings](#port-mappings)

## What it uses [ᐞ](#table-of-contents)

<a id="what-it-uses"></a>

* Existing root `compose.yaml`
* The `development` target in the root `Dockerfile`, selected by `compose.yaml`
* A small Compose override: `.devcontainer/docker-compose.devcontainer.yml`

The shared development image also includes [fzf](../doc/FZF.md), with Bash and Fish
key bindings for fuzzy file selection, history search, and navigation, and
ShellCheck for directly linting shell scripts. The [testing guide](../doc/TESTING.md#selecting-validation)
describes its use and the separate workflow lint.

CI validates the merged Compose override and parses `devcontainer.json` when the
Compose validation category is selected. Keep `devcontainer.json` strict JSON,
without comments or trailing commas. This checks syntax, not the Dev Container
schema or IDE attachment.

To reproduce from the repository root on the Docker host with the PHP
development service running:

```bash
docker compose -f compose.yaml -f .devcontainer/docker-compose.devcontainer.yml config --quiet
docker compose exec -T php python3 -m json.tool .devcontainer/devcontainer.json /dev/null
```

## How to use [ᐞ](#table-of-contents)

<a id="how-to-use"></a>

1. Open the repository in VS Code.
2. Run **Dev Containers: Reopen in Container**.
3. The container attaches to the `php` service with workspace at `/app`.

The post-create hook installs Composer dependencies when `vendor/` is missing,
then runs `make ensure-config-schema`. If `config/schema.json` is missing, that
target rebuilds the development cache and may update tracked
`config/reference.php`. An existing schema is not changed by the target.

## Python tooling [ᐞ](#table-of-contents)

<a id="python-tooling"></a>

The shared `development` image explicitly installs Debian's `python3` and
`python3-venv` packages. This applies to both Dev Containers and the regular
Compose development environment; Python is not added to the production image.
The default Python interpreter is in `/home/dev/.venv`, owned by `dev`.
`VIRTUAL_ENV` and `PATH` are configured in the image, so `python`, `python3`,
and `python -m pip` use this environment automatically in `make bash`,
`make fish`, IDE Dev Container terminals, and `docker compose exec php`. No
shell-specific activation or host Python installation is needed.

Use the Make target for the documentation checker. Run it from the repository
root on the Docker host or inside the PHP development container:

```bash
make check-skills
```

For interpreter diagnostics, run Python directly **inside the PHP development
container**, not on the host. Open a container shell with `make bash` or
`make fish`, or use an IDE Dev Container terminal. From the repository root
inside the container:

```bash
python3 --version
python3 -c 'import sys; print(sys.executable); print(sys.prefix)'
```

The interpreter and prefix should point to `/home/dev/.venv`.

Run the checker from the repository root inside the PHP development container,
or on the Docker host with that service running:

```bash
make check-skills
```

For third-party packages, run `python -m pip install <package>` inside the
container to install into the default development venv. These installations are
container-local and are lost when the container is recreated; required shared
tooling belongs in the Dockerfile.

Do not install packages into Debian's system Python with `sudo pip`,
`pip --user`, or `--break-system-packages`. The existing `thefuck` shell helper
is installed in its own virtual environment at `/home/dev/.local/share/thefuck`,
with its command linked into `/home/dev/.local/bin` for Bash and Fish.

CI also uses the existing Compose `php` development service for project tools.
The shared bootstrap calls `make ci-start`, then commands such as
`make check-skills` execute in that container. The [CI Compose override](../docker/ci-compose.yaml)
skips the application entrypoint, keeps PHP available for commands, and mounts
the Composer cache. `make ci-stop` cleans up after the job; no separate
documentation image is used.

Rebuild the development image after pulling this change. Use your IDE's Dev
Container rebuild action, or follow the root [container rebuild instructions](../README.md#building-containers).

## UID/GID mapping [ᐞ](#table-of-contents)

<a id="uidgid-mapping"></a>

The dev container override sets defaults for required Compose variables:

* `HOST_UID` defaults to `1000`
* `HOST_GID` defaults to `1000`

If your host user is different, export variables before launching VS Code:

```bash
export HOST_UID="$(id -u)"
export HOST_GID="$(id -g)"
code /home/wnd/PhpstormProjects/symfony-flex-backend
```

## Services started by default [ᐞ](#table-of-contents)

<a id="services-started-by-default"></a>

* `php`
* `mariadb`
* `nginx`
* `dozzle`
* `adminer`

## Port mappings [ᐞ](#table-of-contents)

<a id="port-mappings"></a>

| Service | Host / Forwarded port | URL |
| --- | --- | --- |
| Nginx (HTTPS) | `8000` | `https://localhost:8000` |
| Nginx (HTTP) | `8080` | `http://localhost:8080` |
| MariaDB | `33060` | `localhost:33060` |
| Dozzle | `8100` | `http://localhost:8100` |
| Adminer | `8200` | `http://localhost:8200` |

Project Make targets run inside the container terminal. Docker lifecycle and
image-management targets, including `make ci-start` and `make ci-stop`, require
a separate host terminal. See [command execution contexts](../doc/COMMANDS.md#commands).

---

[Back to previous](../README.md)
