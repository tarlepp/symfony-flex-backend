ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Configuration and information
$(call REGISTER_TARGET,application-info,information,wrapped,,Read application information)
$(call REGISTER_TARGET,ci-detect-changes,information,wrapped,,Preview CI validation selection)
$(call REGISTER_TARGET,ci-diagnostics,information,host)
$(call REGISTER_TARGET,configuration,information,wrapped,,Read application configuration)
$(call REGISTER_TARGET,project-stats,information,wrapped,,Read project statistics)
$(call REGISTER_TARGET,tool-versions,information,wrapped,,Read development environment tool versions)
$(call REGISTER_TARGET,tool-versions-production,information,host)
$(call REGISTER_TARGET,tool-versions-stack-production,information,host)
else
# Configuration and information

application-info: ## Display Symfony application information
	@bin/console about $(ANSI_FLAG)

ci-detect-changes: ## Preview CI selection for committed changes (BASE_SHA=HEAD^ HEAD_SHA=HEAD)
	@bash -eu -c '\
		output=$${GITHUB_OUTPUT:-}; \
		if [ -z "$$output" ]; then \
			output=$$(mktemp); \
			trap '\''rm -f "$$output"'\'' EXIT; \
		fi; \
		COLOR=$(NATIVE_COLOR) \
			CI_JOB_PREVIEW_INDENT="  " \
			GITHUB_OUTPUT="$$output" \
			GITHUB_STEP_SUMMARY= \
			bash scripts/ci/ci-detect-changes.sh'

ci-diagnostics: ## Inspect bounded CI PHP container state without logs or environment
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@bash scripts/output/command-output.sh "CI PHP container diagnostics" \
		$(INDENT_OUTPUT) bash scripts/ci/ci-failure-diagnostics.sh
endif

configuration: ## Display the current application configuration
	@echo | jq -r . ${APPLICATION_CONFIG}

project-stats: ## Display working-tree statistics or committed changes (BASE_SHA and HEAD_SHA require full IDs)
	@bash -eu -c '\
		if [ "$${BASE_SHA+x}$${HEAD_SHA+x}" = "" ]; then \
			exec bash scripts/reports/project-stats.sh; \
		fi; \
		if [ -z "$${BASE_SHA:-}" ] || [ -z "$${HEAD_SHA:-}" ]; then \
			bash scripts/output/command-output.sh --status FAIL "BASE_SHA and HEAD_SHA must be supplied together as nonempty full commit IDs"; \
			exit 64; \
		fi; \
		exec bash scripts/reports/project-stats.sh "--base=$$BASE_SHA" "--head=$$HEAD_SHA"'

tool-versions: ## Display PHP development-container runtimes, dependencies, and tools
	@ANSI_FLAG=$(ANSI_FLAG) bash scripts/reports/tool-versions.sh

tool-versions-production: ## Inspect running production Compose PHP runtime; no development tools required
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_RUN,Read production PHP runtime versions,$(INDENT_OUTPUT) bash -eu -c '\
		MAKE_CONTEXT_TARGET=tool-versions-production bash scripts/make/compose-context.sh php $(COMPOSE_PROD); \
		exec $(COMPOSE_PROD) exec -T -w /app --env COLOR --env NO_COLOR --env NATIVE_COLOR \
			php bash scripts/reports/tool-versions.sh --production',Production PHP runtime inventory completed)
endif

tool-versions-stack-production: ## Inspect Docker and running production Compose nginx and MariaDB versions
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_RUN,Read production stack versions,$(INDENT_OUTPUT) bash scripts/reports/tool-versions.sh --stack $(COMPOSE_PROD),Production stack inventory completed)
endif
endif
