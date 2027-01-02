<?php
declare(strict_types = 1);

/**
 * /src/Security/Provider/ApiKeyUserProvider.php
 */

namespace App\Security\Provider;

use App\Entity\ApiKey;
use App\Repository\ApiKeyRepository;
use App\Security\ApiKeyUser;
use App\Security\Interfaces\ApiKeyUserProviderInterface;
use App\Security\RolesService;
use Override;
use Symfony\Component\Security\Core\Exception\UnsupportedUserException;
use Symfony\Component\Security\Core\Exception\UserNotFoundException;
use Symfony\Component\Security\Core\User\UserInterface;
use Symfony\Component\Security\Core\User\UserProviderInterface;

/**
 * @template-implements UserProviderInterface<ApiKeyUser>
 */
class ApiKeyUserProvider implements ApiKeyUserProviderInterface, UserProviderInterface
{
    public function __construct(
        private readonly ApiKeyRepository $apiKeyRepository,
        private readonly RolesService $rolesService,
    ) {
    }

    #[Override]
    public function supportsClass(string $class): bool
    {
        return $class === ApiKeyUser::class;
    }

    #[Override]
    public function loadUserByIdentifier(string $identifier): ApiKeyUser
    {
        $apiKey = $this->getApiKeyForToken($identifier);

        if ($apiKey === null) {
            throw new UserNotFoundException('API key is not valid');
        }

        return new ApiKeyUser($apiKey, $this->rolesService->getInheritedRoles($apiKey->getRoles()));
    }

    #[Override]
    public function refreshUser(UserInterface $user): UserInterface
    {
        throw new UnsupportedUserException('API key cannot refresh user');
    }

    #[Override]
    public function getApiKeyForToken(string $token): ?ApiKey
    {
        $apiKey = $this->apiKeyRepository->findOneBy([
            'tokenHash' => ApiKey::hashToken($token),
        ]);

        return $apiKey === null || $apiKey->hasExpired() ? null : $apiKey;
    }

    #[Override]
    public function getApiKeyForUser(ApiKeyUser $apiKeyUser): ?ApiKey
    {
        return $this->apiKeyRepository->find($apiKeyUser->getApiKeyIdentifier());
    }
}
