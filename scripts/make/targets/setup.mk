# Setup, dependencies and application maintenance

install: ## Install project Composer dependencies
	$(call MUTATION_WARNING,Installing application dependencies and rebuilding autoloaders; Composer hooks may modify cache)
	@composer install --no-progress --optimize-autoloader $(ANSI_FLAG)

install-tools: ## Install composer tools dependencies
	$(call MUTATION_WARNING,Installing tool dependencies and rebuilding their autoloaders)
	@php -d memory_limit=-1 $(COMPOSER_BIN) bin all install --no-progress --optimize-autoloader $(ANSI_FLAG)

update: ## Update composer dependencies
	$(call MUTATION_WARNING,Updating application dependencies and lockfiles; Composer hooks may update tools and application cache)
	@php -d memory_limit=-1 /usr/bin/composer update --with-all-dependencies --optimize-autoloader $(ANSI_FLAG)

update-tools: ## Update composer tools dependencies
	$(call MUTATION_WARNING,Updating dependency versions and lockfiles in tool groups)
	@php -d memory_limit=-1 $(COMPOSER_BIN) bin all update --no-progress --optimize-autoloader $(ANSI_FLAG)

configure-ci: ## Configure the application and JWT keys for CI only
	@test "$$GITHUB_ACTIONS" = true || { bash scripts/output/command-output.sh --status FAIL "configure-ci is restricted to GitHub Actions."; exit 1; }
	$(call MUTATION_WARNING,Overwriting .env and .env.test from CI templates and replacing configured JWT keys)
	@cp .env.gh-actions .env
	@cp .env.gh-actions .env.test
	@$(MAKE) generate-jwt-keys

generate-jwt-keys: ## Generates JWT auth keys
	$(call MUTATION_WARNING,Replacing configured JWT keys; existing tokens may become invalid)
	@mkdir -p config/jwt
	@rm -f ${JWT_SECRET_KEY}
	@rm -f ${JWT_PUBLIC_KEY}
	@openssl genrsa -passout pass:${JWT_PASSPHRASE} -out ${JWT_SECRET_KEY} -aes256 4096
	@openssl rsa -passin pass:${JWT_PASSPHRASE} -pubout -in ${JWT_SECRET_KEY} -out ${JWT_PUBLIC_KEY}
	@chmod 644 ${JWT_SECRET_KEY}
	@chmod 644 ${JWT_PUBLIC_KEY}

generate-ssl-cert: ## Generate self signed SSL certificates inside the PHP container
	$(call MUTATION_WARNING,Replacing local CA and TLS keys and certificates in docker/nginx/ssl; OpenSSL may prompt for input)
	@cd docker/nginx/ssl && ./create-keys.sh

local-configuration: ## Create local configuration files
	$(call MUTATION_WARNING,Overwriting .env.local and secrets/application.local.json with template configuration)
	@cp /app/.env /app/.env.local
	@cp /app/secrets/application.json /app/secrets/application.local.json
	@sed -i "s/application\.json/application\.local\.json/g" .env.local
	@bash scripts/output/command-output.sh --status INFO "Edit secrets/application.local.json for your local requirements"

cache-clear: ## Clears the cache
	$(call MUTATION_WARNING,Removing application cache; it will be regenerated as needed)
ifdef CONSOLE
	@bin/console cache:clear --no-warmup $(ANSI_FLAG)
else
	@rm -rf var/cache/*
endif

cache-warmup: cache-clear ## Warms up an empty cache
ifdef CONSOLE
	@bin/console cache:warmup $(ANSI_FLAG)
else
	@bash scripts/output/command-output.sh --status SKIP "Cache warmup skipped: bin/console is unavailable; cache cleanup completed"
endif

clear: ## Clean vendor and tool dependencies
	$(call MUTATION_WARNING,Deleting vendor and tool vendor directories; dependencies must be reinstalled)
	@rm -rf vendor
	@${MAKE} clear-tools

clear-tools: ## Clears all tools dependencies
	$(call MUTATION_WARNING,Deleting vendor directories under tools; tool dependencies must be reinstalled)
	@find tools -type d -name vendor -prune -exec rm -rf -- {} +
	@bash scripts/output/command-output.sh --status INFO "Restart development containers after reinstalling dependencies"
