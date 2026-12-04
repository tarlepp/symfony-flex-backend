<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/UserRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\LogLoginFailure;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\LogLoginFailureRepository;
use App\Resource\LogLoginFailureResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method LogLoginFailureResource getResource()
 * @method LogLoginFailureRepository getRepository()
 */
final class LogLoginFailureRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = LogLoginFailure::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = LogLoginFailureRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = LogLoginFailureResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'user',
    ];
}
