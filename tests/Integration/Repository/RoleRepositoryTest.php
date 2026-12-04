<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/UserRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\Role;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\RoleRepository;
use App\Resource\RoleResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method RoleResource getResource()
 * @method RoleRepository getRepository()
 */
final class RoleRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = Role::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = RoleRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = RoleResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'userGroups',
        'createdBy',
        'updatedBy',
    ];
}
