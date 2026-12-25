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

# Detect the current runtime once; callers can still override either flag.
ifneq ("$(wildcard /.dockerenv)", "")
	INSIDE_DOCKER_CONTAINER = 1
	INSIDE_CONTAINER_RUNTIME = 1
else
	INSIDE_DOCKER_CONTAINER = 0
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
ifneq ($(origin SHELLCHECK),undefined)
export SHELLCHECK
endif
ifneq ($(origin ACTION_FILE),undefined)
export ACTION_FILE
endif
ifneq ($(origin TOOL_PINS_FILE),undefined)
export TOOL_PINS_FILE
endif
ifneq ($(origin COMPOSER_CACHE_DIR),undefined)
export COMPOSER_CACHE_DIR
endif
ifneq ($(origin BASE_SHA),undefined)
export BASE_SHA
endif
ifneq ($(origin HEAD_SHA),undefined)
export HEAD_SHA
endif
ifneq ($(origin OLD_DOCKERFILE),undefined)
export OLD_DOCKERFILE
endif
shell_quote = '$(subst ','"'"',$(1))'

native_color = $(shell \
	COLOR=$(call shell_quote,$(COLOR)) \
	NO_COLOR=$(call shell_quote,$(NO_COLOR)) \
	MAKE_TERMOUT=$(call shell_quote,$(MAKE_TERMOUT)) \
	TERM=$(call shell_quote,$(TERM)) \
	bash -c '\
		if [ -n "$$NO_COLOR" ]; then \
			printf never; \
		elif [ "$$COLOR" = always ]; then \
			printf always; \
		elif [ "$$COLOR" = auto ] && \
			[ -n "$$MAKE_TERMOUT" ] && [ "$$TERM" != dumb ]; then \
			printf always; \
		else \
			printf never; \
		fi')

ifeq ($(origin NATIVE_COLOR),undefined)
NATIVE_COLOR := $(native_color)
endif
# Command-line color controls must override an inherited NATIVE_COLOR value.
ifneq ($(findstring command line,$(origin COLOR) $(origin NO_COLOR)),)
NATIVE_COLOR := $(native_color)
endif
export NATIVE_COLOR
export COMPOSE_ANSI := $(NATIVE_COLOR)
export OUTPUT_COMPACT_TOP_LEVEL := 1
INDENT_OUTPUT := python3 scripts/output/native-output.py --indent --compact-status-spacing

# Progress indicator policy: auto (interactive terminal outside CI), always or never
export PROGRESS ?= auto

# Forward environment variable names only; never interpolate their values.
CONTAINER_ENVIRONMENT := \
	CI DATABASE_URL XDEBUG_MODE DEPENDENCY_OPTIONS SHELLCHECK ACTION_FILE TOOL_PINS_FILE \
	COMPOSER_CACHE_DIR OLD_DOCKERFILE RECIPE \
	OUTPUT_RUN_GROUPED OUTPUT_RUN_TARGET OUTPUT_RUN_TARGET_ACTIVE GITHUB_OUTPUT \
	COVERALLS_REPO_TOKEN COVERALLS_RUN_LOCALLY \
	BASE_SHA HEAD_SHA EVENT_NAME \
	GITHUB_TOKEN GITHUB_ACTIONS GITHUB_RUN_ID GITHUB_RUN_NUMBER GITHUB_JOB \
	GITHUB_REF GITHUB_SHA GITHUB_HEAD_REF GITHUB_REPOSITORY GITHUB_EVENT_NAME \
	GITHUB_BASE_REF GITHUB_SERVER_URL

CONTAINER_ENVIRONMENT_OPTIONS = \
	--env COLOR \
	--env NO_COLOR \
	--env NATIVE_COLOR \
	--env PROGRESS \
	--env OUTPUT_PROGRESS_SHARED \
	$(foreach name,$(CONTAINER_ENVIRONMENT),$(if $(filter undefined,$(origin $(name))),,--env $(name)))

.DEFAULT_GOAL := help

# REGISTER_TARGET fields: $(1) name, $(2) help group, $(3) execution
# (host/wrapped/direct), $(4) risk, $(5) optional display label.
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

# Each fragment registers metadata before dispatch and defines recipes afterward.
TARGET_MAKEFILES := \
	scripts/make/targets/information.mk \
	scripts/make/targets/tests.mk \
	scripts/make/targets/quality.mk \
	scripts/make/targets/checks.mk \
	scripts/make/targets/reports.mk \
	scripts/make/targets/setup.mk \
	scripts/make/targets/lifecycle.mk \
	scripts/make/targets/docker.mk

TARGET_FRAGMENT_PHASE := registry
include $(TARGET_MAKEFILES)

ci-detect-changes: export BASE_SHA ?= HEAD^
ci-detect-changes: export HEAD_SHA ?= HEAD
ci-detect-changes: export EVENT_NAME ?= pull_request
ci-detect-changes: export OUTPUT_RUN_GROUPED := 1

# Avoid an idle spinner overwriting the interactive recipe selection.
recipe-update: export PROGRESS := never

# Target-specific completion behavior.
ifeq ($(strip $(CONSOLE)),)
cache-warmup: export OUTPUT_SUCCESS_STATUS := SKIP
endif

# Preserve the distinction between analysis completion and upload success.
psalm-shepherd psalm-github: export OUTPUT_SUCCESS_MESSAGE := Psalm analysis completed; local report: build/psalm.json; Shepherd upload success is not verified
report-coveralls: export OUTPUT_SUCCESS_MESSAGE := Coveralls client completed; consult native HTTP status for upload confirmation

# Classify goals before selecting the host-forwarding or local execution path.
HOST_APPLICATION_GOALS :=
HOST_TARGET_GOALS :=
ifeq ($(INSIDE_DOCKER_CONTAINER),0)
HOST_APPLICATION_GOALS := $(filter-out $(HOST_TARGETS),$(MAKECMDGOALS))
endif
ifneq ($(strip $(HOST_APPLICATION_GOALS)),)
HOST_TARGET_GOALS := $(filter $(HOST_TARGETS),$(MAKECMDGOALS))
endif

.PHONY: $(COMMAND_TARGETS)

# Forward application goals from the host; keep host-only goals local in mixed calls.
ifneq ($(strip $(HOST_APPLICATION_GOALS)),)
.PHONY: $(MAKECMDGOALS)
$(HOST_APPLICATION_GOALS):
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) MAKE_CONTEXT_TARGET=$(call shell_quote,$@) bash scripts/make/compose-context.sh php $(COMPOSE_EXEC)
	@if [ "$$COLOR" = auto ]; then \
		if [ -t 2 ] && [ "$${TERM:-}" != dumb ]; then \
			COLOR=always; \
		else \
			COLOR=never; \
		fi; \
		export COLOR; \
	fi; \
	if [ "$$PROGRESS" = auto ]; then \
		if [ -t 2 ] && [ "$${TERM:-}" != dumb ] && [ -z "$${CI:-}" ] && [ -z "$${NO_COLOR:-}" ]; then \
			PROGRESS=always; \
		else \
			PROGRESS=never; \
		fi; \
		export PROGRESS; \
	fi; \
	if [ -z "$${OUTPUT_PROGRESS_SHARED:-}" ]; then \
		if [ -t 1 ] && [ -t 2 ]; then \
			OUTPUT_PROGRESS_SHARED=1; \
		else \
			OUTPUT_PROGRESS_SHARED=0; \
		fi; \
		export OUTPUT_PROGRESS_SHARED; \
	fi; \
	$(if $(filter tool-versions,$@),bash scripts/output/command-output.sh --run "Read Docker and stack service versions" bash scripts/reports/tool-versions.sh --stack $(COMPOSE_EXEC) || exit $$?;,) \
	HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) $(COMPOSE_EXEC) exec -T $(CONTAINER_ENVIRONMENT_OPTIONS) php bash scripts/make/make.sh $@
endif # Host-forwarded goals

ifneq ($(strip $(HOST_TARGET_GOALS)),)
$(HOST_TARGET_GOALS):
	@$(MAKE) $@
endif

# Locally executed goals either receive a wrapper or use their native recipe.
ifeq ($(strip $(HOST_APPLICATION_GOALS)),)
WRAPPED_GOALS := $(filter $(WRAPPED_TARGETS),$(MAKECMDGOALS))
ifeq ($(COMMAND_OUTPUT_RUN),1)
WRAPPED_GOALS :=
endif

ifneq ($(strip $(WRAPPED_GOALS)),)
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

HOST_CONTEXT_FAILURE = @bash scripts/output/command-output.sh --status FAIL "Run this target on the Docker host, not inside a container (make $@)"; exit 1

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
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) MAKE_CONTEXT_TARGET=$(call shell_quote,$@) bash scripts/make/compose-context.sh $(1) $(2)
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
		env OUTPUT_COMPACT_TOP_LEVEL=1 HELP_COMPACT=$(call shell_quote,$(HELP_COMPACT)) \
		bash scripts/make/make-help.sh "$(GROUP)" $(TARGET_MAKEFILES)

info:
	@PROGRESS=never bash scripts/output/command-output.sh --run "Command information" bash scripts/output/command-output.sh --status INFO '$(subst ','"'"',$(info_msg))'

# Optional Symfony command options, for example --format=json --locked.
export DEPENDENCY_OPTIONS ?=

# Recipes stay out of host forwarding and wrapped-output dispatch.
TARGET_FRAGMENT_PHASE := recipes
include $(TARGET_MAKEFILES)
endif # Wrapped-goal dispatch
endif # Local execution path
