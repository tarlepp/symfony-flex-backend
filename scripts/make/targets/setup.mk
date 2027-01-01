ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Setup, dependencies and application maintenance
$(call REGISTER_TARGET,install,setup,wrapped,,Install application dependencies)
$(call REGISTER_TARGET,ensure-config-schema,setup,wrapped,DESTRUCTIVE,Ensure Symfony configuration schema exists)
$(call REGISTER_TARGET,install-tools,setup,wrapped,,Install tool dependencies)
$(call REGISTER_TARGET,update,setup,wrapped,,Update application dependencies)
$(call REGISTER_TARGET,update-tools,setup,wrapped,,Update tool dependencies)
$(call REGISTER_TARGET,recipe-update,setup,wrapped,OVERWRITE,Update one Symfony recipe)
$(call REGISTER_TARGET,sync-composer-php,setup,direct,OVERWRITE)
$(call REGISTER_TARGET,configure-ci,setup,wrapped,OVERWRITE,Configure CI environment and JWT keys)
$(call REGISTER_TARGET,generate-jwt-keys,setup,wrapped,OVERWRITE,Generate JWT key pair)
$(call REGISTER_TARGET,generate-ssl-cert,setup,wrapped,OVERWRITE,Create local TLS certificates)
$(call REGISTER_TARGET,trust-ssl-cert,setup,host)
$(call REGISTER_TARGET,local-configuration,setup,wrapped,OVERWRITE,Create local configuration)
$(call REGISTER_TARGET,cache-clear,setup,wrapped,DESTRUCTIVE,Clear application cache)
$(call REGISTER_TARGET,cache-warmup,setup,wrapped,DESTRUCTIVE,Rebuild application cache)
$(call REGISTER_TARGET,clear,setup,wrapped,DESTRUCTIVE,Remove application and tool dependencies)
$(call REGISTER_TARGET,clear-tools,setup,wrapped,DESTRUCTIVE,Remove tool dependencies)
else
# Setup, dependencies and application maintenance

install: ## Install project Composer dependencies
	$(call MUTATION_WARNING,Installing application dependencies and rebuilding autoloaders; Composer hooks may modify cache)

	@composer install --no-progress --optimize-autoloader $(ANSI_FLAG)

	@$(MAKE) ensure-config-schema

ensure-config-schema: ## Generate missing Symfony configuration schema
	@if [ -e config/schema.json ] || [ -L config/schema.json ]; then \
		if [ ! -f config/schema.json ]; then \
			printf '%s\n' 'config/schema.json exists but is not a regular file.' >&2; \
			exit 1; \
		fi; \
	else \
		bash scripts/output/command-output.sh --status WARN "Rebuilding the development cache may update config/reference.php"; \
		APP_ENV=dev APP_DEBUG=1 bin/console cache:clear --no-warmup $(ANSI_FLAG) || exit $$?; \
		if [ ! -s config/schema.json ]; then \
			printf '%s\n' 'Symfony did not generate config/schema.json.' >&2; \
			exit 1; \
		fi; \
	fi

install-tools: ## Install Composer tool dependencies
	$(call MUTATION_WARNING,Installing tool dependencies and rebuilding their autoloaders)

	@php -d memory_limit=-1 $(COMPOSER_BIN) bin all install --no-progress --optimize-autoloader $(ANSI_FLAG)

update: ## Update Composer dependencies
	$(call MUTATION_WARNING,Updating application dependencies and lockfiles; Composer hooks may update tools and application cache)

	@php -d memory_limit=-1 /usr/bin/composer update --with-all-dependencies --optimize-autoloader $(ANSI_FLAG)

update-tools: ## Update Composer tool dependencies
	$(call MUTATION_WARNING,Updating dependency versions and lockfiles in tool groups)

	@php -d memory_limit=-1 $(COMPOSER_BIN) bin all update --no-progress --optimize-autoloader $(ANSI_FLAG)

recipe-update: ## Select and stage one Symfony recipe (optional RECIPE=vendor/package)
	$(call MUTATION_WARNING,Flex stages recipe changes; conflicts or partial changes may remain on failure)

	@XDEBUG_MODE=off python3 scripts/ci/recipe-updates.py --local "$${RECIPE:-}"

sync-composer-php: ## Synchronize PHP patch platform in manifests and locks (OLD_DOCKERFILE=container path required)
	@bash scripts/output/command-output.sh "Composer PHP patch synchronization" \
		$(INDENT_OUTPUT) bash -eu -c '\
			if [ -z "$${OLD_DOCKERFILE:-}" ] || [ ! -f "$$OLD_DOCKERFILE" ] || [ ! -r "$$OLD_DOCKERFILE" ]; then \
				printf "%s\n" "OLD_DOCKERFILE must name a readable old Dockerfile inside the PHP container." >&2; \
				exit 64; \
			fi; \
			bash scripts/output/command-output.sh --status WARN "May overwrite Composer PHP requirements and lockfiles; no packages are installed; partial changes may remain on failure"; \
			exec bash scripts/sync-composer-php.sh < "$$OLD_DOCKERFILE"'

configure-ci: ## Configure application and JWT keys (GitHub Actions only)
	@test "$$GITHUB_ACTIONS" = true || { bash scripts/output/command-output.sh --status FAIL "configure-ci is restricted to GitHub Actions."; exit 1; }

	$(call MUTATION_WARNING,Overwriting .env and .env.test from CI templates and replacing configured JWT keys)

	@cp .env.gh-actions .env
	@cp .env.gh-actions .env.test

	@$(MAKE) generate-jwt-keys

generate-jwt-keys: ## Generate JWT authentication keys
	$(call MUTATION_WARNING,Replacing configured JWT keys; existing tokens may become invalid)

	@mkdir -p config/jwt
	@rm -f ${JWT_SECRET_KEY}
	@rm -f ${JWT_PUBLIC_KEY}

	@openssl genrsa -passout pass:${JWT_PASSPHRASE} -out ${JWT_SECRET_KEY} -aes256 4096
	@openssl rsa -passin pass:${JWT_PASSPHRASE} -pubout -in ${JWT_SECRET_KEY} -out ${JWT_PUBLIC_KEY}

	@chmod 644 ${JWT_SECRET_KEY}
	@chmod 644 ${JWT_PUBLIC_KEY}

generate-ssl-cert: ## Create or renew missing or expiring local HTTPS certificates
	$(call MUTATION_WARNING,Replacing missing or expiring certificates in docker/nginx/ssl/local; valid ones are kept)

	@bash docker/nginx/ssl/create-keys.sh

trust-ssl-cert: ## Trust the local HTTPS certificates in the browsers of this computer
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash docker/nginx/ssl/trust-ca.sh
endif

local-configuration: ## Overwrite .env.local and secrets/application.local.json from templates
	$(call MUTATION_WARNING,Overwriting .env.local and secrets/application.local.json with template configuration)

	@cp /app/.env /app/.env.local
	@cp /app/secrets/application.json /app/secrets/application.local.json
	@sed -i "s/application\.json/application\.local\.json/g" .env.local

	@bash scripts/output/command-output.sh --status INFO "Edit secrets/application.local.json for your local requirements"

cache-clear: ## Clear the application cache
	$(call MUTATION_WARNING,Removing application cache; it will be regenerated as needed)

ifdef CONSOLE
	@bin/console cache:clear --no-warmup $(ANSI_FLAG)
else
	@rm -rf var/cache/*
endif

cache-warmup: cache-clear ## Clear and warm up the application cache
ifdef CONSOLE
	@bin/console cache:warmup $(ANSI_FLAG)
else
	@bash scripts/output/command-output.sh --status SKIP "Cache warmup skipped: bin/console is unavailable; cache cleanup completed"
endif

clear: ## Remove application and tool dependencies
	$(call MUTATION_WARNING,Deleting vendor and tool vendor directories; dependencies must be reinstalled)

	@rm -rf vendor

	@${MAKE} clear-tools

clear-tools: ## Remove tool dependencies
	$(call MUTATION_WARNING,Deleting vendor directories under tools; tool dependencies must be reinstalled)

	@find tools -type d -name vendor -prune -exec rm -rf -- {} +

	@bash scripts/output/command-output.sh --status INFO "Restart development containers after reinstalling dependencies"
endif
