<?php
declare(strict_types = 1);

/**
 * /src/Security/Interfaces/ApiKeyUserProviderInterface.php
 */

namespace App\Security\Interfaces;

use App\Entity\ApiKey;
use App\Repository\ApiKeyRepository;
use App\Security\ApiKeyUser;
use App\Security\RolesService;

interface ApiKeyUserProviderInterface
{
    public function __construct(ApiKeyRepository $apiKeyRepository, RolesService $rolesService);

    /**
     * Method to fetch ApiKey entity for specified token, expired API keys are not returned.
     */
    public function getApiKeyForToken(string $token): ?ApiKey;

    /**
     * Method to fetch ApiKey entity of already authenticated API key user.
     */
    public function getApiKeyForUser(ApiKeyUser $apiKeyUser): ?ApiKey;
}
