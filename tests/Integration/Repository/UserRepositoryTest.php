<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/UserRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\User;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\UserRepository;
use App\Resource\UserResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method UserResource getResource()
 * @method UserRepository getRepository()
 */
final class UserRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = User::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = UserRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = UserResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'createdBy',
        'updatedBy',
        'userGroups',
        'logsRequest',
        'logsLogin',
        'logsLoginFailure',
    ];

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $searchColumns = [
        'username',
        'firstName',
        'lastName',
        'email',
    ];
}
