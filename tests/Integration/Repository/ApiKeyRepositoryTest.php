<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/UserRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\ApiKey;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\ApiKeyRepository;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Resource\ApiKeyResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method ApiKeyResource getResource()
 * @method ApiKeyRepository getRepository()
 */
final class ApiKeyRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = ApiKey::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = ApiKeyRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = ApiKeyResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'userGroups',
        'logsRequest',
        'createdBy',
        'updatedBy',
    ];
}
