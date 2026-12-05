ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Dependency, security and license checks
$(call REGISTER_TARGET,check-action-updates,checks,direct)
$(call REGISTER_TARGET,show-action-pins,checks,direct)
$(call REGISTER_TARGET,show-workflow-tool-pins,checks,direct)
$(call REGISTER_TARGET,check-workflow-tool-updates,checks,direct)
$(call REGISTER_TARGET,check-action-updates-strict,checks,direct)
$(call REGISTER_TARGET,check-dependencies-latest,checks,direct)
$(call REGISTER_TARGET,check-dependencies-minor,checks,direct)
$(call REGISTER_TARGET,check-dependencies-patch,checks,direct)
$(call REGISTER_TARGET,check-licenses,checks,wrapped,,Read dependency license summary)
$(call REGISTER_TARGET,check-security,checks,direct)
$(call REGISTER_TARGET,pre-pr-checks,checks,host,OVERWRITE,Run CI-selected local PR checks)
$(call REGISTER_TARGET,pre-pr-checks-all,checks,host,OVERWRITE,Run all local PR checks)
else
# Dependency, security and license checks

check-action-updates: ## Check pinned GitHub Actions and available updates
	@bash scripts/output/command-output.sh --progress "GitHub Action pins and available updates" bash scripts/output/action-update-output.sh ./scripts/checks/check-action-updates.sh

show-action-pins: ## Print current Action and workflow-tool pins as Markdown without network lookups
	@bash scripts/output/command-output.sh "Current Action and workflow-tool pins" \
		./scripts/checks/check-action-updates.sh --current-pins-md

show-workflow-tool-pins: ## Print validated workflow-tool pins as TSV (TOOL_PINS_FILE=manifest)
	@bash scripts/output/command-output.sh "Workflow-tool pin inventory" \
		bash -c 'exec python3 scripts/checks/workflow-validator-pins.py "$${TOOL_PINS_FILE-scripts/checks/workflow-validators.json}"'

check-workflow-tool-updates: ## Check workflow tools only; fail on updates or lookup errors
	@bash scripts/output/command-output.sh "Workflow tool updates (strict)" \
		$(INDENT_OUTPUT) env ACTION_OUTPUT_WRAPPED=1 ./scripts/checks/check-action-updates.sh --tools-only

check-action-updates-strict: ## Check Actions and workflow tools; fail on updates or lookup errors
	@bash scripts/output/command-output.sh "Action and workflow-tool updates (strict)" \
		$(INDENT_OUTPUT) env ACTION_OUTPUT_WRAPPED=1 ./scripts/checks/check-action-updates.sh

check-dependencies-latest: ## Check vendor dependencies for latest updates
	@bash scripts/output/command-output.sh "Vendor dependency update check (latest)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-dependencies-minor: ## Check vendor dependencies for minor updates
	@bash scripts/output/command-output.sh "Vendor dependency update check (minor)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php --level=minor $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-dependencies-patch: ## Check vendor dependencies for patch updates
	@bash scripts/output/command-output.sh "Vendor dependency update check (patch)" \
		$(INDENT_OUTPUT) php scripts/checks/check-dependencies.php --level=patch $(DEPENDENCY_OPTIONS) $(ANSI_FLAG)

check-licenses: ## Check vendor licenses
	@bash -o pipefail -c '\
		XDEBUG_MODE=off composer license --format=json | \
			jq -r '"'"'.dependencies[] | .license | join(" OR ") | if length == 0 then "UNSPECIFIED" else . end'"'"' | \
			sort | \
			uniq -c | \
			sort -rn | \
			awk '"'"'{ \
				if (ENVIRON["NATIVE_COLOR"] == "always" && ENVIRON["NO_COLOR"] == "" && match($$0, /[0-9]+/)) \
					printf "%s\033[34m%s\033[0m%s\n", substr($$0, 1, RSTART-1), substr($$0, RSTART, RLENGTH), substr($$0, RSTART+RLENGTH); \
				else print \
			}'"'"''

check-security: ## Check installed dependencies for known vulnerabilities
	@bash scripts/checks/check-security.sh

pre-pr-checks: ## Run locally reproducible checks selected for the PR commit range; may overwrite reports and image tags
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	+@bash scripts/make/pre-pr-checks.sh
endif

pre-pr-checks-all: ## Run every locally reproducible core PR check; may overwrite reports; builds images overwriting local pre-PR tags
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	+@bash scripts/make/pre-pr-checks.sh --all
endif
pre-pr-checks pre-pr-checks-all: export XDEBUG_MODE := coverage
endif
