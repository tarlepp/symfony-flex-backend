ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Docker lifecycle and interactive sessions (host)
$(call REGISTER_TARGET,bash,lifecycle,host)
$(call REGISTER_TARGET,ci-start,lifecycle,host)
$(call REGISTER_TARGET,daemon,lifecycle,host)
$(call REGISTER_TARGET,daemon-build,lifecycle,host)
$(call REGISTER_TARGET,daemon-prod,lifecycle,host)
$(call REGISTER_TARGET,fish,lifecycle,host)
$(call REGISTER_TARGET,logs,lifecycle,host)
$(call REGISTER_TARGET,start,lifecycle,host)
$(call REGISTER_TARGET,start-build,lifecycle,host)
$(call REGISTER_TARGET,start-prod,lifecycle,host)
$(call REGISTER_TARGET,ci-stop,lifecycle,host,DESTRUCTIVE)
$(call REGISTER_TARGET,stop,lifecycle,host,DESTRUCTIVE)
else
# Docker lifecycle and interactive sessions (host)

bash: ## Get bash inside PHP container
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,php,$(COMPOSE_EXEC))

	$(call STREAM_COMMAND,Opening Bash in the PHP container,env HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) $(COMPOSE_EXEC) exec php bash --rcfile /app/scripts/make/bashrc.sh -i)
endif

ci-start: ## Build and start the Compose PHP development service for CI
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@if [ "$(CI_PREBUILT)" != "" ] && [ "$(CI_PREBUILT)" != "true" ]; then \
		echo "CI_PREBUILT must be empty or true." >&2; exit 1; \
	fi

	$(call MUTATION_WARNING,Building and starting only the CI PHP service; application initialization is disabled)

	@mkdir -p "$${COMPOSER_CACHE_DIR:-/tmp/symfony-backend-composer-cache}"

	$(call COMPOSE_RUN,Build and start the CI PHP service,$(COMPOSE_CI) up $(if $(filter true,$(CI_PREBUILT)),--no-build --pull never,--build) --detach --no-deps php,CI PHP service started; application initialization and readiness were not verified)
endif

daemon: ## Start development in background; may install dependencies, replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,docker compose)

	$(call MUTATION_WARNING,Starting development services; entrypoints may install dependencies generate keys and run migrations)

	$(call COMPOSE_RUN,Start development services in background,docker compose up --detach,Development containers started; readiness was not verified)
endif

daemon-build: ## Build and start development in background; may install dependencies, replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,docker compose)

	$(call MUTATION_WARNING,Building and starting development services; entrypoints may install dependencies generate keys and run migrations)

	$(call COMPOSE_RUN,Build and start development services in background,docker compose up --build --detach,Development containers built and started; readiness was not verified)
endif

daemon-prod: ## Build and start local production in background; may replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,$(COMPOSE_PROD))

	$(call MUTATION_WARNING,Building and starting local production; initialization may generate keys and run migrations; waiting for Compose health checks)

	$(call COMPOSE_RUN,Build and start local production; wait for Compose health checks,$(COMPOSE_PROD) up --build --detach --wait,Local production services passed Compose running/health checks; HTTP was not verified)
endif

fish: ## Get fish inside PHP container
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,php,$(COMPOSE_EXEC))

	$(call STREAM_COMMAND,Opening Fish in the PHP container,env HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) $(COMPOSE_EXEC) exec php fish --init-command 'source /app/scripts/make/make-shell.fish')
endif

logs: ## Follow PHP, nginx and MariaDB container logs
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,logs,docker compose)

	$(call STREAM_COMMAND,Following PHP nginx and MariaDB logs; Ctrl-C stops following,env HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) docker compose logs --follow php nginx mariadb)
endif

start: ## Start and attach to development; may install dependencies, replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,docker compose)

	$(call MUTATION_WARNING,Starting and attaching to development services; entrypoints may install dependencies generate keys and run migrations; Ctrl-C requests shutdown)

	$(call COMPOSE_RUN,Start and attach to development services,docker compose up,Development foreground session ended; readiness was not verified,PROGRESS=never)
endif

start-build: ## Build, start and attach to development; may install dependencies, replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,docker compose)

	$(call MUTATION_WARNING,Building and attaching to development services; entrypoints may install dependencies generate keys and run migrations; Ctrl-C requests shutdown)

	$(call COMPOSE_RUN,Build and attach to development services,docker compose up --build,Development build and foreground session ended; readiness was not verified,PROGRESS=never)
endif

start-prod: ## Build, start and attach to local production; may replace JWT keys and run migrations
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call COMPOSE_CONTEXT,idle,$(COMPOSE_PROD))

	$(call MUTATION_WARNING,Building and attaching to local production; initialization may generate keys and run migrations; Ctrl-C requests shutdown)

	$(call COMPOSE_RUN,Build and attach to local production services,$(COMPOSE_PROD) up --build,Local production foreground session ended,PROGRESS=never)
endif

ci-stop: ## Stop and remove CI containers and networks; retain named volumes
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call MUTATION_WARNING,Stopping and removing CI containers and networks; named volumes are retained)

	$(call COMPOSE_RUN,Stop CI containers,$(COMPOSE_CI) down,CI containers stopped and removed; named volumes retained)
endif

stop: ## Stop and remove application containers and networks; retain named volumes
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	$(call MUTATION_WARNING,Stopping and removing application containers and networks; named volumes are retained)

	$(call COMPOSE_RUN,Stop application containers,docker compose down,Application containers stopped and removed; named volumes retained)
endif
endif
