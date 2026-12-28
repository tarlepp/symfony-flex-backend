ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Linting and static analysis
$(call REGISTER_TARGET,check-requirements,quality,direct)
$(call REGISTER_TARGET,check-skills,quality,direct)
$(call REGISTER_TARGET,composer-require-checker,quality,wrapped)
$(call REGISTER_TARGET,composer-unused,quality,wrapped)
$(call REGISTER_TARGET,composer-validate,quality,wrapped,,Validate composer.json)
$(call REGISTER_TARGET,lint-configuration,quality,wrapped)
$(call REGISTER_TARGET,lint-markdown,quality,wrapped,,Markdown documentation)
$(call REGISTER_TARGET,lint-python,quality,wrapped,,Lint Python files)
$(call REGISTER_TARGET,typecheck-python,quality,wrapped,,Check Python types)
$(call REGISTER_TARGET,lint-workflows,quality,direct)
$(call REGISTER_TARGET,lint-composite-action-shell,quality,direct)
$(call REGISTER_TARGET,lint-compose,quality,host)
$(call REGISTER_TARGET,check-composer-cache,quality,direct)
$(call REGISTER_TARGET,lint-yaml,quality,wrapped,,Lint Symfony YAML)
$(call REGISTER_TARGET,phplint,quality,wrapped,,Lint PHP files)
$(call REGISTER_TARGET,php-parallel-lint,quality,wrapped,,Lint PHP files parallel)
$(call REGISTER_TARGET,ecs,quality,wrapped,,Check PHP coding style)
$(call REGISTER_TARGET,phpcs,quality,wrapped,,Check PHP coding standards)
$(call REGISTER_TARGET,phpinsights,quality,wrapped,,Analyze PHP code quality)
$(call REGISTER_TARGET,phpstan,quality,wrapped,DESTRUCTIVE,Analyze PHP with PHPStan)
$(call REGISTER_TARGET,phpstan-github,quality,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,psalm,quality,wrapped,DESTRUCTIVE,Analyze PHP with Psalm)
$(call REGISTER_TARGET,psalm-github,quality,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,psalm-shepherd,quality,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,composer-normalize,quality,wrapped,OVERWRITE)
$(call REGISTER_TARGET,ecs-fix,quality,wrapped,OVERWRITE)
else
# Linting and static analysis

check-requirements: ## Check application runtime requirements
	@bash scripts/output/command-output.sh --run \
		"Application runtime requirements" \
		$(INDENT_OUTPUT) \
		bash scripts/output/native-output.sh env TERM_PROGRAM=$(if $(filter always,$(NATIVE_COLOR)),Hyper,) XDEBUG_MODE=off php ./vendor/bin/requirements-checker

check-skills: ## Validate skill and agent metadata, hook configuration, and repository Markdown links
	@bash scripts/output/command-output.sh "Skill, agent, hook, and documentation checks" \
		$(INDENT_OUTPUT) python3 scripts/checks/check-skills.py

composer-require-checker: ## Check declared Composer dependencies against code
	@XDEBUG_MODE=off php /app/vendor/bin/composer-require-checker $(ANSI_FLAG)

composer-unused: ## Find unused Composer packages
	@XDEBUG_MODE=off php /app/vendor/bin/composer-unused --configuration=/app/composer-unused.php $(ANSI_FLAG)

composer-validate: ## Validate composer.json
	@composer validate --no-check-version $(ANSI_FLAG)

lint-configuration: ## Validate the configured application JSON
	@if php -r 'exit(json_decode(file_get_contents($$argv[1])) ? 0 : 1);' \
		"$(APPLICATION_CONFIG)"; then \
		bash scripts/output/command-output.sh --status INFO "No errors in configuration file '$(APPLICATION_CONFIG)'"; \
	else \
		status=$$?; \
		bash scripts/output/command-output.sh --status FAIL \
			"Could not validate JSON in configuration file '$(APPLICATION_CONFIG)'"; \
		exit $$status; \
	fi

lint-markdown: ## Lint Markdown files
	@bash scripts/output/markdown-output.sh bash -lc '\
		if command -v pnpm >/dev/null 2>&1; then \
			pnpm dlx markdownlint-cli2 \
				"**/*.md" "!vendor/**" "!var/**" "!node_modules/**" \
				"!tools/**/vendor/**" "!.git/**"; \
		elif [ -f "$${HOME}/.nvm/nvm.sh" ]; then \
			. "$${HOME}/.nvm/nvm.sh" && \
				nvm use --silent default >/dev/null && \
				pnpm dlx markdownlint-cli2 \
					"**/*.md" "!vendor/**" "!var/**" "!node_modules/**" \
					"!tools/**/vendor/**" "!.git/**"; \
		else \
			echo "pnpm is not available. Rebuild the PHP development image."; \
			exit 127; \
		fi'

lint-python: ## Lint Python files with Ruff
	@bash scripts/output/command-output.sh "Python correctness checks" \
		python3 scripts/output/native-output.py --indent ruff check .

typecheck-python: ## Check Python types with Pyright
	@bash scripts/output/command-output.sh "Python type analysis" \
		bash -c '. "$$HOME/.nvm/nvm.sh" && python3 scripts/output/native-output.py --indent pyright'

lint-workflows: ## Validate GitHub workflows, embedded shell, and local action metadata
	@bash scripts/output/command-output.sh "GitHub workflows and local action metadata" \
		$(INDENT_OUTPUT) bash scripts/checks/lint-workflows.sh

lint-composite-action-shell: ## Check one action's shell (ACTION_FILE=metadata SHELLCHECK=executable required)
	@bash scripts/output/command-output.sh "Composite action shell validation" \
		$(INDENT_OUTPUT) bash -c '\
			if [ -z "$${ACTION_FILE:-}" ] || [ -z "$${SHELLCHECK:-}" ]; then \
				printf "%s\n" "ACTION_FILE and SHELLCHECK are required; supply container paths." >&2; \
				exit 64; \
			fi; \
			exec python3 scripts/checks/check-composite-action-shell.py --shellcheck "$$SHELLCHECK" "$$ACTION_FILE"'

lint-compose: ## Validate all Compose variants and Dev Container JSON using the existing CI PHP service
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@bash scripts/output/command-output.sh "Compose variants and Dev Container JSON" \
		$(INDENT_OUTPUT) bash scripts/ci/ci-validate-compose.sh
endif

check-composer-cache: ## Check Composer cache path and write access (COMPOSER_CACHE_DIR required)
	@bash scripts/output/command-output.sh "Composer cache configuration and write access" \
		$(INDENT_OUTPUT) bash scripts/ci/check-composer-cache.sh

lint-yaml: ## Lint config YAML files
	@@bin/console lint:yaml config --parse-tags $(ANSI_FLAG)

phplint: ## Lint PHP files with PHPLint
	@XDEBUG_MODE=off php ./vendor/bin/phplint lint $(ANSI_FLAG)

php-parallel-lint: ## Lint PHP files with `php-parallel-lint`
	@./vendor/bin/parallel-lint --exclude .git --exclude app --exclude tools --exclude var --exclude vendor $(COLORS_FLAG) --show-deprecated --blame .

ecs: ## Check PHP coding style with ECS
	@php ./vendor/bin/ecs --version

	@bash scripts/output/native-output.sh php ./vendor/bin/ecs $(ANSI_FLAG) --clear-cache src tests

phpcs: ## Check PHP coding standards with PHP CodeSniffer
	@php ./vendor/bin/phpcs --version

	@php ./vendor/bin/phpcs --standard=phpcs.xml.dist $(COLORS_FLAG) -p src tests

phpinsights: ## Analyze PHP code quality with PHP Insights
	@php -d error_reporting=0 ./vendor/bin/phpinsights analyse $(ANSI_FLAG) --no-interaction --min-quality=95 --min-complexity=85 --min-architecture=100 --min-style=100

ifeq ($(ANALYZER_LOCK_HELD),1)
phpstan: ## Analyze PHP code with PHPStan; clear application cache
	@@bin/console cache:clear $(ANSI_FLAG)
	@bin/console cache:clear $(ANSI_FLAG)
	@sleep 3

	@./tools/02_phpstan/vendor/phpstan/phpstan/phpstan --version

	@./tools/02_phpstan/vendor/phpstan/phpstan/phpstan -v $(ANSI_FLAG)

phpstan-github: ## Analyze PHP with PHPStan using GitHub output; clear application cache
	@@bin/console cache:clear $(ANSI_FLAG)
	@bin/console cache:clear $(ANSI_FLAG)
	@sleep 3

	@./vendor/bin/phpstan --version

	@./vendor/bin/phpstan -v --error-format=github --no-ansi

psalm: ## Analyze PHP code with Psalm; clear application cache and overwrite build/psalm.json
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)

	@php ./vendor/bin/psalm --version

	@php ./vendor/bin/psalm --no-cache --show-info=true --report=./build/psalm.json $(PSALM_COLOR_FLAG)

	$(call REPORT_PATHS,JSON report: build/psalm.json,build/psalm.json)

psalm-github: ## Analyze PHP with Psalm using GitHub output and Shepherd; clear application cache and overwrite build/psalm.json
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)

	@php ./vendor/bin/psalm --version

	@php ./vendor/bin/psalm --no-cache --shepherd --show-info=true --report=./build/psalm.json --output-format=github --monochrome

	$(call REPORT_PATHS,Local JSON report: build/psalm.json; Shepherd submission status is reported by Psalm; upload success is not verified,build/psalm.json)

psalm-shepherd: ## Analyze PHP with Psalm and submit to Shepherd; clear application cache and overwrite build/psalm.json
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)

	@php ./vendor/bin/psalm --version

	@php ./vendor/bin/psalm --no-cache --shepherd --show-info=true --report=./build/psalm.json $(PSALM_COLOR_FLAG)

	$(call REPORT_PATHS,Local JSON report: build/psalm.json; Shepherd submission status is reported by Psalm; upload success is not verified,build/psalm.json)
else
phpstan phpstan-github psalm psalm-github psalm-shepherd:
ifneq ($(findstring n,$(filter-out --%,$(firstword $(MAKEFLAGS)))),)
	+@$(MAKE) ANALYZER_LOCK_HELD=1 $@
else
	@mkdir -p var
	+@flock var/.static-analyzers.lock $(MAKE) ANALYZER_LOCK_HELD=1 $@
endif
endif

composer-normalize: ## Normalize composer.json
	$(call MUTATION_WARNING,Rewriting composer.json into normalized formatting)

	@composer normalize $(ANSI_FLAG)

ecs-fix: ## Fix PHP coding style with ECS
	$(call MUTATION_WARNING,Applying coding-standard fixes to files under src and tests)

	@php ./vendor/bin/ecs --version

	@bash scripts/output/native-output.sh php ./vendor/bin/ecs $(ANSI_FLAG) src tests --clear-cache --fix
endif
