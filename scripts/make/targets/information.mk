# Configuration and information

application-info: ## Display Symfony application information
	@bin/console about $(ANSI_FLAG)

ci-detect-changes: ## Preview CI selection for committed changes (BASE_SHA=HEAD^ HEAD_SHA=HEAD)
	@bash -eu -c 'output=$${GITHUB_OUTPUT:-}; if [ -z "$$output" ]; then output=$$(mktemp); trap '\''rm -f "$$output"'\'' EXIT; fi; COLOR=$(NATIVE_COLOR) CI_JOB_PREVIEW_INDENT="  " GITHUB_OUTPUT="$$output" GITHUB_STEP_SUMMARY= bash scripts/ci/ci-detect-changes.sh'

configuration: ## Prints out application current configuration
	@echo | jq -r . ${APPLICATION_CONFIG}

project-stats: ## Create simple project stats
	@./scripts/reports/project-stats.sh

tool-versions: ## Display PHP development-container runtimes, dependencies, and tools
	@ANSI_FLAG=$(ANSI_FLAG) bash scripts/reports/tool-versions.sh
