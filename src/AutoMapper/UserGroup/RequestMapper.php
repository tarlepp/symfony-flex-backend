<?php
declare(strict_types = 1);

/**
 * /src/AutoMapper/UserGroup/RequestMapper.php
 */

namespace App\AutoMapper\UserGroup;

use App\AutoMapper\RestRequestMapper;
use App\Entity\Role;
use App\Resource\RoleResource;
use Override;
use Throwable;

class RequestMapper extends RestRequestMapper
{
    /**
     * @var array<int, non-empty-string>
     */
    #[Override]
    protected static array $properties = [
        'name',
        'role',
    ];

    public function __construct(
        private readonly RoleResource $roleResource,
    ) {
    }

    /**
     * @throws Throwable
     */
    protected function transformRole(string $role): Role
    {
        return $this->roleResource->getReference($role);
    }
}
