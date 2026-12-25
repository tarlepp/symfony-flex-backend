ifeq ($(TARGET_FRAGMENT_PHASE),registry)
# Docker images and host maintenance (host)
$(call REGISTER_TARGET,docker-builder-platforms,docker,host)
$(call REGISTER_TARGET,docker-image-check-updates,docker,host)
$(call REGISTER_TARGET,docker-image-check-updates-advisory,docker,host)
$(call REGISTER_TARGET,docker-check-php-minor,docker,host)
$(call REGISTER_TARGET,docker-image-digest,docker,host)
$(call REGISTER_TARGET,docker-image-verify-pins,docker,host)
$(call REGISTER_TARGET,docker-setup-qemu,docker,host)
$(call REGISTER_TARGET,docker-build-multi-platform,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-build-platform,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-build-pre-pr-development,docker,host,OVERWRITE,Build development Docker image)
$(call REGISTER_TARGET,docker-build-pre-pr-production,docker,host,OVERWRITE,Build production Docker image)
$(call REGISTER_TARGET,docker-image-update-pins,docker,host,OVERWRITE)
$(call REGISTER_TARGET,docker-kill-containers,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-prune,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-remove-containers,docker,host,DESTRUCTIVE)
$(call REGISTER_TARGET,docker-remove-images,docker,host,DESTRUCTIVE)
else
# Docker images and host maintenance (host)
# Multi-platform image inputs can be passed as Make variables or prompted interactively.
# See doc/DOCKER_MULTI_PLATFORM.md; Docker commands run on the host, including CI.

docker-builder-platforms: ## Show platforms supported by current buildx builder
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@./scripts/docker/docker-images.sh platforms
endif

docker-image-check-updates: ## Report newer stable Docker Hub and GHCR image versions
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@IMAGE="$(IMAGE)" bash scripts/output/command-output.sh --progress "Docker image version checks" ./scripts/docker/docker-images.sh check-updates
endif

docker-image-check-updates-advisory: ## Report image updates as warnings; lookup errors still fail (IMAGE optional)
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@IMAGE=$(call shell_quote,$(IMAGE)) bash scripts/output/command-output.sh "Docker image version checks (advisory)" \
		$(INDENT_OUTPUT) ./scripts/docker/docker-images.sh check-updates --advisory
endif

docker-check-php-minor: ## Check next PHP minor using a temporary development image; leave tracked files unchanged
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@bash scripts/output/command-output.sh "PHP minor readiness" \
		$(INDENT_OUTPUT) ./scripts/docker/docker-images.sh check-php-minor
endif

docker-image-digest: ## Show multi-platform index digest for image (asks IMAGE)
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@IMAGE="$(IMAGE)" bash scripts/output/command-output.sh --progress "Docker image digest inspection" ./scripts/docker/docker-images.sh digest
endif

docker-image-verify-pins: ## Verify external FROM and COPY image pins are multi-platform and match their tags
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@DOCKER_VERIFY_WRAPPED=1 bash scripts/output/command-output.sh "Repository Dockerfile pins (live registry verification)" ./scripts/docker/docker-images.sh verify
endif

docker-setup-qemu: ## Install QEMU emulators for cross-platform builds (asks PLATFORMS)
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@PLATFORMS="$(PLATFORMS)" ./scripts/docker/docker-images.sh setup-qemu
endif

docker-build-multi-platform: ## Build and push multi-platform image (asks PLATFORMS, DOCKERFILE, TARGET, TAG, BUILDER)
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@PLATFORMS="$(PLATFORMS)" DOCKERFILE="$(DOCKERFILE)" TARGET="$(TARGET)" TAG="$(TAG)" BUILDER="$(BUILDER)" ./scripts/docker/docker-images.sh push
endif

docker-build-platform: ## Build image for single platform (asks PLATFORM, DOCKERFILE, TARGET, TAG)
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@PLATFORM="$(PLATFORM)" DOCKERFILE="$(DOCKERFILE)" TARGET="$(TARGET)" TAG="$(TAG)" ./scripts/docker/docker-images.sh build
endif

docker-build-pre-pr-development: ## Build and load the pre-PR development image
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@OUTPUT_RUN_TARGET_ACTIVE=1 bash scripts/output/command-output.sh --run "$(COMMAND_LABEL)" \
		python3 scripts/output/native-output.py --indent \
		docker buildx build --progress plain --pull --load --target development --tag symfony-flex-backend:pre-pr-development .
endif

docker-build-pre-pr-production: ## Build and load the pre-PR production image
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@OUTPUT_RUN_TARGET_ACTIVE=1 bash scripts/output/command-output.sh --run "$(COMMAND_LABEL)" \
		python3 scripts/output/native-output.py --indent \
		docker buildx build --progress plain --pull --load --target production --no-cache-filter production --tag symfony-flex-backend:pre-pr-production .
endif

docker-image-update-pins: ## Apply same-major minor/patch updates and refresh Dockerfile image digests
ifeq ($(INSIDE_CONTAINER_RUNTIME), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@bash scripts/output/command-output.sh --progress "Update Dockerfile image pins" ./scripts/docker/docker-images.sh update-pins
endif

docker-kill-containers: ## Kill running Docker containers across the host, including other projects
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash scripts/docker/docker-maintenance.sh kill
endif

docker-prune: ## Kill running containers across the host and prune unused Docker resources, including eligible volumes (data loss)
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@bash scripts/docker/docker-maintenance.sh prune
endif

docker-remove-containers: ## Remove Docker containers across the host, including other projects
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash scripts/docker/docker-maintenance.sh containers
endif

docker-remove-images: ## Remove Docker images across the host, including other projects
ifeq ($(INSIDE_DOCKER_CONTAINER), 1)
	$(HOST_CONTEXT_FAILURE)
else
	@HOST_UID=$(HOST_UID) HOST_GID=$(HOST_GID) bash scripts/docker/docker-maintenance.sh images
endif
endif
