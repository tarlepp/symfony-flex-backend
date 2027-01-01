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
$(call REGISTER_TARGET,test-command-output-core,tests,direct)
$(call REGISTER_TARGET,test-make-launcher,tests,direct)
$(call REGISTER_TARGET,test-make-check-output,tests,direct)
$(call REGISTER_TARGET,test-make-quality-output,tests,direct)
$(call REGISTER_TARGET,test-make-lifecycle-output,tests,direct)
$(call REGISTER_TARGET,test-make-information-output,tests,direct)
$(call REGISTER_TARGET,test-pre-pr-checks,tests,direct)
$(call REGISTER_TARGET,test-check-outcomes,tests,direct)
$(call REGISTER_TARGET,test-workflow-output,tests,direct)
$(call REGISTER_TARGET,test-composer-updates,tests,direct)
$(call REGISTER_TARGET,test-composite-action-shell,tests,direct)
$(call REGISTER_TARGET,test-ci-gates,tests,direct)
$(call REGISTER_TARGET,test-analyzer-workflow,tests,direct)
$(call REGISTER_TARGET,test-composer-cache,tests,direct)
$(call REGISTER_TARGET,test-ci-workflow-steps,tests,direct)
$(call REGISTER_TARGET,test-standalone-workflow-steps,tests,direct)
$(call REGISTER_TARGET,test-docker-image-workflow,tests,direct)
$(call REGISTER_TARGET,test-cve-remediation,tests,direct)
$(call REGISTER_TARGET,test-local-certificates,tests,direct)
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

test-command-output-core: ## Test shared command output and streaming offline
	@bash scripts/output/command-output.sh "Shared command output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/output/tests/command-output-test.py

test-make-launcher: ## Test Make launcher and shell integration offline
	@bash scripts/output/command-output.sh "Make launcher regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/make/tests/make-launcher-test.py

test-make-check-output: ## Test Make check command output offline
	@bash scripts/output/command-output.sh "Make check output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/make/tests/make-check-output-test.py

test-make-quality-output: ## Test Make quality and maintenance command output offline
	@bash scripts/output/command-output.sh "Make quality output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/make/tests/make-quality-output-test.py

test-make-lifecycle-output: ## Test Make lifecycle and Docker entrypoint output offline
	@bash scripts/output/command-output.sh "Make lifecycle output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/make/tests/make-lifecycle-output-test.py

test-make-information-output: ## Test Make help, information and report output offline
	@bash scripts/output/command-output.sh "Make information output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/make/tests/make-information-output-test.py

test-pre-pr-checks: ## Test pre-PR check selection and routing offline
	@bash scripts/output/command-output.sh "Pre-PR check selection regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE bash scripts/make/tests/pre-pr-checks-test.sh

test-check-outcomes: ## Test informational and blocking checker outcomes offline
	@bash scripts/output/command-output.sh "Checker outcome regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/checks/tests/check-outcomes-test.py

test-workflow-output: ## Test workflow validator output and caching offline
	@bash scripts/output/command-output.sh "Workflow output regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/checks/tests/lint-workflows-output-test.py

test-composer-updates: ## Test Composer update automation offline
	@bash scripts/output/command-output.sh "Composer update regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/checks/tests/composer-updates-test.py

test-composite-action-shell: ## Test composite action shell validation (SHELLCHECK=executable)
	@bash scripts/output/command-output.sh "Composite action shell regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/checks/tests/composite-action-shell-test.py "$${SHELLCHECK:-shellcheck}"

test-ci-gates: ## Test CI gate decisions and summaries offline
	@bash scripts/output/command-output.sh "CI gate regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/ci/tests/ci-gates-test.py

test-analyzer-workflow: ## Test analyzer job wiring, gates and reports offline
	@bash scripts/output/command-output.sh "Analyzer workflow regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/ci/tests/analyzer-workflow-test.py

test-composer-cache: ## Test Composer cache path and writability checks offline
	@bash scripts/output/command-output.sh "Composer cache regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/ci/tests/composer-cache-test.py

test-ci-workflow-steps: ## Test core CI workflow callers offline
	@bash scripts/output/command-output.sh "Core CI workflow regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/ci/tests/ci-workflow-steps-test.py

test-standalone-workflow-steps: ## Test standalone workflow callers offline
	@bash scripts/output/command-output.sh "Standalone workflow regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/ci/tests/standalone-workflow-steps-test.py

test-docker-image-workflow: ## Test Docker image maintenance workflow offline
	@bash scripts/output/command-output.sh "Docker image workflow regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/docker/tests/docker-image-workflow-test.py

test-cve-remediation: ## Test CVE remediation boundaries offline
	@bash scripts/output/command-output.sh "CVE remediation regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/docker/tests/cve-remediation-test.py

test-local-certificates: ## Test local HTTPS certificate creation and browser trust offline
	@bash scripts/output/command-output.sh "Local HTTPS certificate regressions (offline)" \
		$(INDENT_OUTPUT) \
		env -u NATIVE_COLOR -u OUTPUT_RUN_GROUPED -u OUTPUT_RUN_TARGET -u OUTPUT_RUN_TARGET_ACTIVE python3 scripts/docker/tests/local-certificates-test.py
endif
