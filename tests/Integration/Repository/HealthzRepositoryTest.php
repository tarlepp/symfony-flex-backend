<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/HealthzRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Healthz;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\HealthzRepository;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Resource\HealthzResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method HealthzResource getResource()
 * @method HealthzRepository getRepository()
 */
final class HealthzRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = Healthz::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = HealthzRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = HealthzResource::class;
}
