<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/UserRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\UserGroup;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\UserGroupRepository;
use App\Resource\UserGroupResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method UserGroupResource getResource()
 * @method UserGroupRepository getRepository()
 */
final class UserGroupRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = UserGroup::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = UserGroupRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = UserGroupResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'role',
        'users',
        'apiKeys',
        'createdBy',
        'updatedBy',
    ];

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $searchColumns = [
        'role.id',
        'name',
    ];
}
