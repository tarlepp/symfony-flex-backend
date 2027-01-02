<?php
declare(strict_types = 1);

/**
 * /src/Security/ApiKeyUser.php
 */

namespace App\Security;

use App\Entity\ApiKey;
use App\Enum\Role;
use App\Security\Interfaces\ApiKeyUserInterface;
use Override;
use Symfony\Component\Security\Core\User\UserInterface;
use function array_unique;

class ApiKeyUser implements ApiKeyUserInterface, UserInterface
{
    private readonly string $apiKeyIdentifier;

    /**
     * @var array<int, string>
     */
    private readonly array $roles;

    /**
     * {@inheritDoc}
     */
    public function __construct(ApiKey $apiKey, array $roles)
    {
        $this->apiKeyIdentifier = $apiKey->getId();
        $this->roles = array_unique([...$roles, Role::API->value]);
    }

    #[Override]
    public function getUserIdentifier(): string
    {
        /** @var non-empty-string */
        return $this->apiKeyIdentifier;
    }

    public function getApiKeyIdentifier(): string
    {
        return $this->apiKeyIdentifier;
    }

    #[Override]
    public function getRoles(): array
    {
        return $this->roles;
    }
}
