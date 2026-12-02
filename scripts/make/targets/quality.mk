# Linting and static analysis

check-requirements: ## Check application runtime requirements
	@bash scripts/output/command-output.sh --run \
		"Application runtime requirements" \
		$(INDENT_OUTPUT) \
		bash scripts/output/native-output.sh env TERM_PROGRAM=$(if $(filter always,$(NATIVE_COLOR)),Hyper,) XDEBUG_MODE=off php ./vendor/bin/requirements-checker

check-skills: ## Validate skill metadata, index coverage, and repository Markdown links inside Docker
	@bash scripts/output/command-output.sh "Skill metadata and documentation links" \
		$(INDENT_OUTPUT) python3 scripts/checks/check-skills.py

composer-require-checker: ## Check the defined dependencies against your code
	@XDEBUG_MODE=off php /app/vendor/bin/composer-require-checker $(ANSI_FLAG)

composer-unused: ## Show unused packages by scanning and comparing package namespaces against your source
	@XDEBUG_MODE=off php /app/vendor/bin/composer-unused $(ANSI_FLAG)

composer-validate: ## Validate `composer.json` file content
	@composer validate --no-check-version $(ANSI_FLAG)

ecs: ## Runs The Easiest Way to Use Any Coding Standard
	@php ./vendor/bin/ecs --version
	@bash scripts/output/native-output.sh php ./vendor/bin/ecs $(ANSI_FLAG) --clear-cache src tests

lint-configuration: ## Lint current defined `application.json` that it contains valid JSON
	@if php -r 'exit(json_decode(file_get_contents($$argv[1])) ? 0 : 1);' "$(APPLICATION_CONFIG)"; then \
		bash scripts/output/command-output.sh --status INFO "No errors in configuration file '$(APPLICATION_CONFIG)'"; \
	else \
		status=$$?; bash scripts/output/command-output.sh --status FAIL "Could not validate JSON in configuration file '$(APPLICATION_CONFIG)'"; exit $$status; \
	fi

lint-markdown: ## Lint Markdown files
	@bash scripts/output/markdown-output.sh bash -lc 'if command -v pnpm >/dev/null 2>&1; then pnpm dlx markdownlint-cli2 "**/*.md" "!vendor/**" "!var/**" "!node_modules/**" "!tools/**/vendor/**" "!.git/**"; elif [ -f "$${HOME}/.nvm/nvm.sh" ]; then . "$${HOME}/.nvm/nvm.sh" && nvm use --silent default >/dev/null && pnpm dlx markdownlint-cli2 "**/*.md" "!vendor/**" "!var/**" "!node_modules/**" "!tools/**/vendor/**" "!.git/**"; else echo "pnpm is not available. Rebuild the PHP development image."; exit 127; fi'

lint-python: ## Lint Python files with Ruff
	@bash scripts/output/command-output.sh "Python correctness checks" \
		python3 scripts/output/native-output.py --indent ruff check .

lint-workflows: ## Validate GitHub workflows, embedded shell, and local action metadata
	@bash scripts/output/command-output.sh "GitHub workflows and local action metadata" \
		$(INDENT_OUTPUT) bash scripts/checks/lint-workflows.sh

lint-yaml: ## Lint config YAML files
	@@bin/console lint:yaml config --parse-tags $(ANSI_FLAG)

php-parallel-lint: ## Lint PHP files with `php-parallel-lint`
	@./vendor/bin/parallel-lint --exclude .git --exclude app --exclude tools --exclude var --exclude vendor $(COLORS_FLAG) --show-deprecated --blame .

phpcs: ## Runs PHP CodeSniffer
	@php ./vendor/bin/phpcs --version
	@php ./vendor/bin/phpcs --standard=PSR2 $(COLORS_FLAG) -p src tests

phpinsights: ## Runs PHP Insights
	@php -d error_reporting=0 ./vendor/bin/phpinsights analyse $(ANSI_FLAG) --no-interaction --min-quality=95 --min-complexity=85 --min-architecture=100 --min-style=100

phplint: ## Runs PHPLint
	@XDEBUG_MODE=off php ./vendor/bin/phplint lint --no-cache $(ANSI_FLAG)

phpstan: ## Runs PHPStan static analysis tool
	@@bin/console cache:clear $(ANSI_FLAG)
	@bin/console cache:clear $(ANSI_FLAG)
	@sleep 3
	@./tools/02_phpstan/vendor/phpstan/phpstan/phpstan --version
	@./tools/02_phpstan/vendor/phpstan/phpstan/phpstan -v $(ANSI_FLAG)

phpstan-github: ## Runs PHPStan static analysis tool (GitHub)
	@@bin/console cache:clear $(ANSI_FLAG)
	@bin/console cache:clear $(ANSI_FLAG)
	@sleep 3
	@./vendor/bin/phpstan --version
	@./vendor/bin/phpstan -v --error-format=github --no-ansi

psalm: ## Runs Psalm static analysis tool
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)
	@php ./vendor/bin/psalm --version
	@php ./vendor/bin/psalm --no-cache --show-info=true --report=./build/psalm.json $(PSALM_COLOR_FLAG)
	$(call REPORT_PATHS,JSON report: build/psalm.json,build/psalm.json)

psalm-github: ## Runs Psalm static analysis tool (GitHub)
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)
	@php ./vendor/bin/psalm --version
	@php ./vendor/bin/psalm --no-cache --shepherd --show-info=true --report=./build/psalm.json --output-format=github --monochrome
	$(call REPORT_PATHS,Local JSON report: build/psalm.json; Shepherd submission status is reported by Psalm; upload success is not verified,build/psalm.json)

psalm-shepherd: ## Runs Psalm static analysis tool + report results to shepherd
	@mkdir -p build
	@@bin/console cache:clear $(ANSI_FLAG)
	@php ./vendor/bin/psalm --version
	@php ./vendor/bin/psalm --no-cache --shepherd --show-info=true --report=./build/psalm.json $(PSALM_COLOR_FLAG)
	$(call REPORT_PATHS,Local JSON report: build/psalm.json; Shepherd submission status is reported by Psalm; upload success is not verified,build/psalm.json)

typecheck-python: ## Check Python types with Pyright
	@bash scripts/output/command-output.sh "Python type analysis" \
		bash -c '. "$$HOME/.nvm/nvm.sh" && python3 scripts/output/native-output.py --indent pyright'

composer-normalize: ## Normalizes `composer.json` file content
	$(call MUTATION_WARNING,Rewriting composer.json into normalized formatting)
	@composer normalize $(ANSI_FLAG)

ecs-fix: ## Runs The Easiest Way to Use Any Coding Standard to fix issues
	$(call MUTATION_WARNING,Applying coding-standard fixes to files under src and tests)
	@php ./vendor/bin/ecs --version
	@bash scripts/output/native-output.sh php ./vendor/bin/ecs $(ANSI_FLAG) src tests --clear-cache --fix
