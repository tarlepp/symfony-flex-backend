ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Reports and uploads
$(call REGISTER_TARGET,validate-junit-report,reports,direct)
$(call REGISTER_TARGET,verify-test-reports,reports,direct)
$(call REGISTER_TARGET,test-report-summary,reports,direct)
$(call REGISTER_TARGET,phploc,reports,wrapped,OVERWRITE,Generate PHPLOC report)
$(call REGISTER_TARGET,phpmetrics,reports,wrapped,OVERWRITE,Generate PhpMetrics report)
$(call REGISTER_TARGET,report-coveralls,reports,wrapped,,Submit coverage to Coveralls)
$(call REGISTER_TARGET,prepare-sonar-reports,reports,wrapped,OVERWRITE,Prepare local Sonar reports; no upload is performed)
else
# Reports and uploads

validate-junit-report: ## Validate existing JUnit input for PhpMetrics without generating reports
	@bash scripts/output/command-output.sh "JUnit report validation" \
		$(INDENT_OUTPUT) python3 scripts/ci/ci-test-reports.py validate-junit

verify-test-reports: ## Verify existing JUnit, Clover, coverage HTML and PhpMetrics HTML reports
	@bash scripts/output/command-output.sh "Required test report verification" \
		$(INDENT_OUTPUT) python3 scripts/ci/ci-test-reports.py verify

test-report-summary: ## Print existing PHPUnit totals and coverage as Markdown without generating reports
	@bash scripts/output/command-output.sh "Test report summary" \
		python3 scripts/ci/ci-test-reports.py summary

phploc: ## Generate a PHPLOC JSON report
	@mkdir -p build

	@if [ "$(NATIVE_COLOR)" = always ] && [ -z "$$NO_COLOR" ]; then \
		bash -o pipefail -c 'XDEBUG_MODE=off php ./vendor/bin/phploc --log-json=./build/phploc.json ./src | \
			awk '"'"'/^(Size|Cyclomatic Complexity|Dependencies|Structure)$$/ { \
				printf "\033[1;34m%s\033[0m\n", $$0; next \
			} \
			match($$0, /[0-9]+(\.[0-9]+)?( \([0-9.]+%\))?$$/) { \
				printf "%s\033[34m%s\033[0m\n", substr($$0, 1, RSTART-1), substr($$0, RSTART); next \
			} \
			{ print }'"'"''; \
	else \
		XDEBUG_MODE=off php ./vendor/bin/phploc --log-json=./build/phploc.json ./src; \
	fi

	$(call REPORT_PATHS,JSON report: build/phploc.json,build/phploc.json)

phpmetrics: ## Generate a PhpMetrics HTML report; if build/logs/junit.xml is missing, run tests that clear build/logs and test cache
	@mkdir -p build/phpmetrics

	$(call MUTATION_WARNING,Writing the HTML report to build/phpmetrics; existing report files may be replaced)

	@if [ ! -f build/logs/junit.xml ] ; then \
		bash scripts/output/command-output.sh --status WARN "build/logs/junit.xml not found; running application tests to generate it" ; \
		$(MAKE) -s run-tests XDEBUG_MODE=coverage || exit $$?; \
	fi;

	@test -f build/logs/junit.xml || { bash scripts/output/command-output.sh --status FAIL "Required report build/logs/junit.xml was not generated"; exit 1; }

	@XDEBUG_MODE=off php ./vendor/bin/phpmetrics --version

	@if [ "$(NATIVE_COLOR)" = always ] && [ -z "$$NO_COLOR" ]; then \
		bash -o pipefail -c 'XDEBUG_MODE=off bash scripts/output/native-output.sh ./vendor/bin/phpmetrics --junit=build/logs/junit.xml --report-html=build/phpmetrics . | \
			python3 scripts/output/phpmetrics-output.py'; \
	else \
		XDEBUG_MODE=off bash scripts/output/native-output.sh ./vendor/bin/phpmetrics --junit=build/logs/junit.xml --report-html=build/phpmetrics .; \
	fi

	$(call REPORT_PATHS,HTML report: build/phpmetrics,build/phpmetrics/index.html)

report-coveralls: ## Upload coverage to Coveralls
	@php ./vendor/bin/php-coveralls -v $(ANSI_FLAG)

prepare-sonar-reports: ## Copy test reports with relative paths for the host-side Sonar action
	@bash scripts/reports/prepare-sonar-reports.sh
endif
