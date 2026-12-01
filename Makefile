# Environment and execution context
ifndef APPLICATION_CONFIG
	# Determine which .env file to use
	ifneq ("$(wildcard .env.local)", "")
		include .env.local
	else
		include .env
	endif
endif

ifndef VERBOSE
MAKEFLAGS += --no-print-directory
endif

# Define used JWT keys paths and passphrase
JWT_PUBLIC_KEY=$$(echo | jq -r .JWT_PUBLIC_KEY ${APPLICATION_CONFIG})
JWT_SECRET_KEY=$$(echo | jq -r .JWT_SECRET_KEY ${APPLICATION_CONFIG})
JWT_PASSPHRASE=$$(echo | jq -r .JWT_PASSPHRASE ${APPLICATION_CONFIG})

ifneq ("$(wildcard /.dockerenv)", "")
	INSIDE_DOCKER_CONTAINER = 1
else
	INSIDE_DOCKER_CONTAINER = 0
endif

ifneq ("$(wildcard /.dockerenv)", "")
	INSIDE_CONTAINER_RUNTIME = 1
else
	INSIDE_CONTAINER_RUNTIME = 0
endif

# Host identity and container tooling
HOST_UID := $(shell id -u)
HOST_GID := $(shell id -g)
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
CONSOLE := $(shell command -v bin/console)
OPENSSL_BIN := $(shell command -v openssl)
PHPDBG := $(shell command -v phpdbg)
COMPOSER_BIN := $(shell command -v composer)
endif
# Compose commands and forwarded environment (names only, never embedded values)
COMPOSE_PROD := docker compose -f compose.yaml -f compose.prod.yaml
COMPOSE_CI := docker compose -f compose.yaml -f docker/ci-compose.yaml
ifdef GITHUB_WORKFLOW
COMPOSE_EXEC := $(COMPOSE_CI)
else
COMPOSE_EXEC := docker compose
endif
# Shared color policy for statuses and native tools
export COLOR ?= auto
export NO_COLOR
shell_quote = '$(subst ','"'"',$(1))'
native_color = $(shell COLOR=$(call shell_quote,$(COLOR)) NO_COLOR=$(call shell_quote,$(NO_COLOR)) MAKE_TERMOUT=$(call shell_quote,$(MAKE_TERMOUT)) TERM=$(call shell_quote,$(TERM)) bash -c 'if [ -z "$$NO_COLOR" ] && { [ "$$COLOR" = always ] || { [ "$$COLOR" = auto ] && [ -n "$$MAKE_TERMOUT" ] && [ "$$TERM" != dumb ]; }; }; then printf always; else printf never; fi')
ifeq ($(origin NATIVE_COLOR),undefined)
NATIVE_COLOR := $(native_color)
endif
ifeq ($(origin COLOR),command line)
NATIVE_COLOR := $(native_color)
endif
ifeq ($(origin NO_COLOR),command line)
NATIVE_COLOR := $(native_color)
endif
export NATIVE_COLOR
export COMPOSE_ANSI := $(NATIVE_COLOR)
export OUTPUT_COMPACT_TOP_LEVEL := 1
INDENT_OUTPUT := python3 scripts/output/native-output.py --indent --compact-status-spacing
# Progress indicator policy: auto (interactive terminal outside CI), always or never
export PROGRESS ?= auto
CONTAINER_ENV = --env COLOR --env NO_COLOR --env NATIVE_COLOR --env PROGRESS --env OUTPUT_PROGRESS_SHARED $(foreach name,\
	CI DATABASE_URL XDEBUG_MODE DEPENDENCY_OPTIONS OUTPUT_RUN_GROUPED OUTPUT_RUN_TARGET OUTPUT_RUN_TARGET_ACTIVE GITHUB_OUTPUT \
	COVERALLS_REPO_TOKEN COVERALLS_RUN_LOCALLY \
	BASE_SHA HEAD_SHA EVENT_NAME \
	GITHUB_TOKEN GITHUB_ACTIONS GITHUB_RUN_ID GITHUB_RUN_NUMBER GITHUB_JOB \
	GITHUB_REF GITHUB_SHA GITHUB_HEAD_REF GITHUB_REPOSITORY GITHUB_EVENT_NAME \
	GITHUB_BASE_REF GITHUB_SERVER_URL,$(if $(filter undefined,$(origin $(name))),,--env $(name)))

.DEFAULT_GOAL := help

# Target metadata: name, help group, execution (host/wrapped/direct), risk, label.
# Registrations and recipes follow help order: group, risk, then target name.
define REGISTER_TARGET
$(if $(filter $(1),$(COMMAND_TARGETS)),$(error Duplicate target metadata: $(1)))
$(if $(filter host wrapped direct,$(3)),,$(error Invalid execution metadata: $(1)))
$(eval COMMAND_TARGETS += $(1))
$(if $(filter host,$(3)),$(eval HOST_TARGETS += $(1)))
$(if $(filter wrapped,$(3)),$(eval WRAPPED_TARGETS += $(1)))
$(eval $(1): COMMAND_LABEL := $(or $(5),$(1))$(if $(filter $(1),$(OUTPUT_RUN_TARGET)), (make $(1))))
endef

# Help entrypoints (not listed in help).
$(call REGISTER_TARGET,help,hidden,host)
$(call REGISTER_TARGET,info,hidden,host)

# Configuration and information
$(call REGISTER_TARGET,application-info,information,wrapped,,Read application information)
$(call REGISTER_TARGET,ci-detect-changes,information,wrapped,,Preview CI validation selection)
$(call REGISTER_TARGET,configuration,information,wrapped,,Read application configuration)
$(call REGISTER_TARGET,project-stats,information,wrapped,,Read project statistics)
$(call REGISTER_TARGET,tool-versions,information,wrapped,,Read development environment tool versions)

ci-detect-changes: export BASE_SHA ?= HEAD^
ci-detect-changes: export HEAD_SHA ?= HEAD
ci-detect-changes: export EVENT_NAME ?= pull_request
ci-detect-changes: export OUTPUT_RUN_GROUPED := 1

# Application tests and tooling regressions
$(call REGISTER_TARGET,infection,tests,wrapped)
$(call REGISTER_TARGET,run-tests,tests,wrapped)
$(call REGISTER_TARGET,run-tests-php,tests,wrapped,,Run PHPUnit tests)
$(call REGISTER_TARGET,run-tests-phpdbg,tests,wrapped)
$(call REGISTER_TARGET,test-command-output,tests,direct)
$(call REGISTER_TARGET,test-docker-images,tests,direct)
$(call REGISTER_TARGET,test-make-routing,tests,direct)

# Linting and static analysis
$(call REGISTER_TARGET,check-requirements,quality,direct)
$(call REGISTER_TARGET,check-skills,quality,direct)
$(call REGISTER_TARGET,composer-require-checker,quality,wrapped)
$(call REGISTER_TARGET,composer-unused,quality,wrapped)
$(call REGISTER_TARGET,composer-validate,quality,wrapped,,Validate composer.json)
$(call REGISTER_TARGET,ecs,quality,wrapped,,Check PHP coding style)
$(call REGISTER_TARGET,lint-configuration,quality,wrapped)
$(call REGISTER_TARGET,lint-markdown,quality,wrapped,,Markdown documentation)
$(call REGISTER_TARGET,lint-python,quality,wrapped,,Lint Python files)
$(call REGISTER_TARGET,lint-workflows,quality,direct)
$(call REGISTER_TARGET,lint-yaml,quality,wrapped,,Lint Symfony YAML)
$(call REGISTER_TARGET,php-parallel-lint,quality,wrapped,,Lint PHP files parallel)
$(call REGISTER_TARGET,phpcs,quality,wrapped,,Check PHP coding standards)
$(call REGISTER_TARGET,phpinsights,quality,wrapped,,Analyze PHP code quality)
$(call REGISTER_TARGET,phplint,quality,wrapped,,Lint PHP files)
$(call REGISTER_TARGET,phpstan,quality,wrapped,,Analyze PHP with PHPStan)
$(call REGISTER_TARGET,phpstan-github,quality,wrapped)
$(call REGISTER_TARGET,psalm,quality,wrapped,,Analyze PHP with Psalm)
$(call REGISTER_TARGET,psalm-github,quality,wrapped)
$(call REGISTER_TARGET,psalm-shepherd,quality,wrapped)
$(call REGISTER_TARGET,typecheck-python,quality,wrapped,,Check Python types)
$(call REGISTER_TARGET,composer-normalize,quality,wrapped,OVERWRITE)
$(call REGISTER_TARGET,ecs-fix,quality,wrapped,OVERWRITE)

# Dependency, security and license checks
$(call REGISTER_TARGET,check-action-updates,checks,direct)
$(call REGISTER_TARGET,check-dependencies-latest,checks,direct)
$(call REGISTER_TARGET,check-dependencies-minor,checks,direct)
$(call REGISTER_TARGET,check-dependencies-patch,checks,direct)
$(call REGISTER_TARGET,check-licenses,checks,wrapped,,Read dependency license summary)
$(call REGISTER_TARGET,check-security,checks,direct)
$(call REGISTER_TARGET,pre-pr-checks,checks,host,OVERWRITE,Run CI-selected local PR checks)
$(call REGISTER_TARGET,pre-pr-checks-all,checks,host,OVERWRITE,Run all local PR checks)

# Reports and uploads
$(call REGISTER_TARGET,phploc,reports,wrapped,,Generate PHPLOC report)
$(call REGISTER_TARGET,phpmetrics,reports,wrapped,,Generate PhpMetrics report)
$(call REGISTER_TARGET,report-coveralls,reports,wrapped,,Submit coverage to Coveralls)
$(call REGISTER_TARGET,prepare-sonar-reports,reports,wrapped,OVERWRITE,Prepare local Sonar reports; no upload is performed)

# Setup, dependencies and application maintenance
$(call REGISTER_TARGET,install,setup,wrapped,,Install application dependencies)
$(call REGISTER_TARGET,install-tools,setup,wrapped,,Install tool dependencies)
$(call REGISTER_TARGET,update,setup,wrapped,,Update application dependencies)
$(call REGISTER_TARGET,update-tools,setup,wrapped,,Update tool dependencies)
$(call REGISTER_TARGET,configure-ci,setup,wrapped,OVERWRITE,Configure CI environment and JWT keys)
$(call REGISTER_TARGET,generate-jwt-keys,setup,wrapped,OVERWRITE,Generate JWT key pair)
$(call REGISTER_TARGET,generate-ssl-cert,setup,wrapped,OVERWRITE,Generate local TLS certificates)
$(call REGISTER_TARGET,local-configuration,setup,wrapped,OVERWRITE,Create local configuration)
$(call REGISTER_TARGET,cache-clear,setup,wrapped,DESTRUCTIVE,Clear application cache)
$(call REGISTER_TARGET,cache-warmup,setup,wrapped,DESTRUCTIVE,Rebuild application cache)
$(call REGISTER_TARGET,clear,setup,wrapped,DESTRUCTIVE,Remove application and tool dependencies)
$(call REGISTER_TARGET,clear-tools,setup,wrapped,DESTRUCTIVE,Remove tool dependencies)

# Docker lifecycle and interactive sessions (host)
$(call REGISTER_TARGET,bash,lifecycle,host)
$(call REGISTER_TARGET,ci-start,lifecycle,host)
$(call REGISTER_TARGET,daemon,lifecycle,host)
$(call REGISTER_TARGET,daemon-build,lifecycle,host)
$(call REGISTER_TARGET,daemon-prod,lifecycle,host)
$(call REGISTER_TARGET,fish,lifecycle,host)
$(call REGISTER_TARGET,logs,lifecycle,host)
$(call REGISTER_TARGET,start,lifecycle,host)
$(call REGISTER_TARGET,start-build,lifecycle,host)
$(call REGISTER_TARGET,start-prod,lifecycle,host)
$(call REGISTER_TARGET,ci-stop,lifecycle,host,DESTRUCTIVE)
$(call REGISTER_TARGET,stop,lifecycle,host,DESTRUCTIVE)

# Docker images and host maintenance (host)
$(call REGISTER_TARGET,docker-builder-platforms,docker,host)
$(call REGISTER_TARGET,docker-image-check-updates,docker,host)
$(call REGISTER_TARGET,docker-image-digest,docker,host)
$(call REGISTER_TARGET,docker-image-verify-pins,docker,host)
$(call REGISTER_TARGET,docker-setup-qemu,docker,host)
$(call REGISTER_TARGET,docker-build-multi-platform,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-build-platform,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-build-pre-pr-development,docker,host,OVERWRITE,Build development Docker image)
$(call REGISTER_TARGET,docker-build-pre-pr-production,docker,host,OVERWRITE,Build production Docker image)
$(call REGISTER_TARGET,docker-image-update-pins,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-kill-containers,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-prune,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-remove-containers,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-remove-images,docker,host,DESTRUCTIVE)


# Completion overrides preserve the distinction between analysis and upload success.
psalm-shepherd psalm-github: export OUTPUT_SUCCESS_MESSAGE := Psalm analysis completed; local report: build/psalm.json; Shepherd upload success is not verified
report-coveralls: export OUTPUT_SUCCESS_MESSAGE := Coveralls client completed; consult native HTTP status for upload confirmation

.PHONY: $(COMMAND_TARGETS)

# Dispatch: forward application goals from the host before decorating recipes.
ifeq ($(INSIDE_DOCKER_CONTAINER),0)
FORWARD_TARGETS := $(filter-out $(HOST_TARGETS),$(MAKECMDGOALS))
endif

ifneq ($(strip $(FORWARD_TARGETS)),)
.PHONY: $(MAKECMDGOALS)
$(FORWARD_TARGETS):
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash scripts/make/compose-context.sh php $(COMPOSE_EXEC)
	@if [ "$$COLOR" = auto ]; then \
		if [ -t 2 ] && [ "$${TERM:-}" != dumb ]; then COLOR=always; else COLOR=never; fi; \
		export COLOR; \
	fi; \
	if [ "$$PROGRESS" = auto ]; then \
		if [ -t 2 ] && [ "$${TERM:-}" != dumb ] && [ -z "$${CI:-}" ] && [ -z "$${NO_COLOR:-}" ]; then PROGRESS=always; else PROGRESS=never; fi; \
		export PROGRESS; \
	fi; \
	if [ -z "$${OUTPUT_PROGRESS_SHARED:-}" ]; then \
		if [ -t 1 ] && [ -t 2 ]; then OUTPUT_PROGRESS_SHARED=1; else OUTPUT_PROGRESS_SHARED=0; fi; \
		export OUTPUT_PROGRESS_SHARED; \
	fi; \
	$(if $(filter tool-versions,$@),bash scripts/output/command-output.sh --run "Read Docker and stack service versions" bash scripts/reports/tool-versions.sh --stack $(COMPOSE_EXEC) || exit $$?;,) \
	HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) $(COMPOSE_EXEC) exec -T $(CONTAINER_ENV) php bash scripts/make/make.sh $@
ifneq ($(filter $(HOST_TARGETS),$(MAKECMDGOALS)),)
$(filter $(HOST_TARGETS),$(MAKECMDGOALS)):
	@$(MAKE) $@
endif
else

# Dispatch: wrap each complete recipe once, preserving dry runs and failures.
WRAPPED_GOALS := $(filter $(WRAPPED_TARGETS),$(MAKECMDGOALS))
ifeq ($(COMMAND_OUTPUT_RUN),1)
WRAPPED_GOALS :=
endif

ifneq ($(strip $(WRAPPED_GOALS)),)
ifeq ($(strip $(CONSOLE)),)
cache-warmup: export OUTPUT_SUCCESS_STATUS := SKIP
endif
$(WRAPPED_GOALS):
ifneq ($(findstring n,$(filter-out --%,$(firstword $(MAKEFLAGS)))),)
	@$(MAKE) COMMAND_OUTPUT_RUN=1 $@
else
	+@OUTPUT_RUN_TARGET_ACTIVE=1 bash scripts/output/command-output.sh --run "$(COMMAND_LABEL)" \
		$(INDENT_OUTPUT) \
		bash scripts/make/make.sh COMMAND_OUTPUT_RUN=1 $@
endif
$(filter-out $(WRAPPED_TARGETS),$(MAKECMDGOALS)):
	@$(MAKE) $@
else

# Recipe helpers (only used after host forwarding and output dispatch)
ANSI_FLAG := $(if $(filter always,$(NATIVE_COLOR)),--ansi,--no-ansi)
COLORS_FLAG := $(if $(filter always,$(NATIVE_COLOR)),--colors,--no-colors)
PSALM_COLOR_FLAG := $(if $(filter never,$(NATIVE_COLOR)),--monochrome)

HOST_CONTEXT_FAILURE = @bash scripts/output/command-output.sh --status FAIL "Run this target on the Docker host, not inside a container"; exit 1

define MUTATION_WARNING
	@bash scripts/output/command-output.sh --status WARN "$(1)"
endef

define STREAM_COMMAND
	@bash scripts/output/command-output.sh --stream "$(1)" $(2)
endef

define REPORT_PATHS
	@bash scripts/output/report-output.sh "$(1)" $(2)
endef

define COMPOSE_CONTEXT
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash scripts/make/compose-context.sh $(1) $(2)
endef

# COMPOSE_RUN label, command, success message[, extra environment]
define COMPOSE_RUN
	@$(4) HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) OUTPUT_SUCCESS_MESSAGE="$(3)" bash scripts/output/command-output.sh --run "$(1)" $(2)
endef

# Manual, documented helper: keep the INFO line unindented for compatibility.
# Pass info_msg as message data; never evaluate it as a shell command.
info_msg := Message

help:
	@PROGRESS=never bash scripts/output/command-output.sh --run "Command help" \
		env OUTPUT_COMPACT_TOP_LEVEL=1 bash scripts/make/make-help.sh "$(GROUP)" $(MAKEFILE_LIST)

info:
	@PROGRESS=never bash scripts/output/command-output.sh --run "Command information" bash scripts/output/command-output.sh --status INFO '$(subst ','"'"',$(info_msg))'

include scripts/make/targets/information.mk

include scripts/make/targets/tests.mk

include scripts/make/targets/quality.mk

# Dependency, security and license checks

# Optional Symfony command options, for example --format=json --locked.
export DEPENDENCY_OPTIONS ?=

check-action-updates: ## Check pinned GitHub Actions and available updates
	@bash scripts/output/command-output.sh --progress "GitHub Action pins and available updates" bash scripts/output/action-update-output.sh ./scripts/checks/check-action-updates.sh

check-dependencies-latest: ## Checks if any vendor dependency can be updated (latest versions)
	@bash scripts/output/command-output.sh "Vendor dependency update check (latest)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-dependencies-minor: ## Checks if any vendor dependency can be updated (only minor versions)
	@bash scripts/output/command-output.sh "Vendor dependency update check (minor)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php --level=minor $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-dependencies-patch: ## Checks if any vendor dependency can be updated (only patch versions)
	@bash scripts/output/command-output.sh "Vendor dependency update check (patch)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php --level=patch $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-licenses: ## Check vendor licenses
	@bash -o pipefail -c 'XDEBUG_MODE=off composer license --format=json | \
		jq -r '"'"'.dependencies[] | .license | join(" OR ") | if length == 0 then "UNSPECIFIED" else . end'"'"' | \
		sort | uniq -c | sort -rn | \
		awk '"'"'{ \
			if (ENVIRON["NATIVE_COLOR"] == "always" && ENVIRON["NO_COLOR"] == "" && match($$0, /[0-9]+/)) \
				printf "%s\033[34m%s\033[0m%s\n", substr($$0, 1, RSTART-1), substr($$0, RSTART, RLENGTH), substr($$0, RSTART+RLENGTH); \
			else print \
		}'"'"''

check-security: ## Checks that application doesn't have installed dependencies with known security vulnerabilities
	@bash scripts/checks/check-security.sh

pre-pr-checks: ## Run locally reproducible checks selected for the PR commit range
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	+@bash scripts/make/pre-pr-checks.sh
endif

pre-pr-checks-all: ## Run every locally reproducible core PR check
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	+@bash scripts/make/pre-pr-checks.sh --all
endif
pre-pr-checks pre-pr-checks-all: export XDEBUG_MODE := coverage

include scripts/make/targets/reports.mk
include scripts/make/targets/setup.mk
include scripts/make/targets/lifecycle.mk
include scripts/make/targets/docker.mk
endif # Wrapped recipe dispatch
endif # Host forwarding dispatch
