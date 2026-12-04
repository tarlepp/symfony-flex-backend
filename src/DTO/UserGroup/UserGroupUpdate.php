<?php
declare(strict_types = 1);

/**
 * /src/Rest/DTO/UserGroup/UserGroupUpdate.php
 */

namespace App\DTO\UserGroup;

use App\Entity\Role;
use App\Validator\Constraints as AppAssert;
use Override;
use Symfony\Component\Validator\Constraints as Assert;

class UserGroupUpdate extends UserGroup
{
    #[Override]
    #[Assert\NotBlank]
    #[Assert\NotNull]
    #[AppAssert\EntityReferenceExists(entityClass: Role::class)]
    protected ?Role $role = null;
}
