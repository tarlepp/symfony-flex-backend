ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Application tests and tooling regressions
$(call REGISTER_TARGET,run-tests,tests,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,run-tests-php,tests,wrapped,DESTRUCTIVE,Run PHPUnit tests)
$(call REGISTER_TARGET,run-tests-phpdbg,tests,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,infection,tests,wrapped,DESTRUCTIVE)
$(call REGISTER_TARGET,test-command-output,tests,direct)
$(call REGISTER_TARGET,test-docker-images,tests,direct)
$(call REGISTER_TARGET,test-make-routing,tests,direct)
$(call REGISTER_TARGET,test-workflow-tool-updates,tests,direct)
else
# Application tests and tooling regressions

run-tests: ## Run PHPUnit tests with phpdbg if available; clear build/logs and test cache
ifndef PHPDBG
	@${MAKE} run-tests-php
else
	@${MAKE} run-tests-phpdbg
endif

run-tests-php: ## Run PHPUnit tests with PHP; clear build/logs and test cache
	@php ./vendor/bin/phpunit --version

	@rm -rf build/logs
	@mkdir -p build/logs
	@rm -rf ./var/cache/test*

	@bin/console cache:warmup --env=test $(ANSI_FLAG)

	@./vendor/bin/phpunit --coverage-clover build/logs/clover.xml --log-junit build/logs/junit.xml --colors=$(NATIVE_COLOR)

	$(call REPORT_PATHS,Test reports: build/logs/clover.xml and build/logs/junit.xml,build/logs/clover.xml build/logs/junit.xml)

run-tests-phpdbg: ## Run PHPUnit tests with phpdbg; clear build/logs and test cache
	@php ./vendor/bin/phpunit --version

	@rm -rf build/logs
	@mkdir -p build/logs
	@rm -rf ./var/cache/test*

	@bin/console cache:warmup --env=test $(ANSI_FLAG)

	@phpdbg -qrr ./vendor/bin/phpunit --coverage-clover build/logs/clover.xml --log-junit build/logs/junit.xml --colors=$(NATIVE_COLOR)

	$(call REPORT_PATHS,Test reports: build/logs/clover.xml and build/logs/junit.xml,build/logs/clover.xml build/logs/junit.xml)

infection: ## Run Infection mutation tests; clear test cache and overwrite reports in build/infection
	@mkdir -p build/infection
	@bin/console cache:clear --env=test $(ANSI_FLAG)

	@./vendor/bin/infection $(ANSI_FLAG) --threads=8 --only-covered --show-mutations --test-framework-options="--testsuite=Functional,Integration,Unit --colors=$(NATIVE_COLOR)"

	@bash scripts/output/command-output.sh --status INFO "Mutation report directory: build/infection; see native output for generated files"

test-command-output: ## Run offline command-output contract regression suites
	@env -u NATIVE_COLOR bash scripts/tests/command-output-contract-test.sh

test-docker-images: ## Test Docker helpers offline with mocks (live pins: docker-image-verify-pins)
	@bash scripts/docker/tests/docker-images-test.sh

test-make-routing: ## Test host and CI container command routing
	@bash scripts/output/command-output.sh "Make container routing (offline mocked tests)" \
		$(INDENT_OUTPUT) \
		env -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE bash scripts/make/tests/make-container-test.sh

test-workflow-tool-updates: ## Test Action and workflow-tool update discovery offline
	@bash scripts/output/command-output.sh "Workflow tool update regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/checks/tests/check-workflow-tool-updates-test.py
endif
