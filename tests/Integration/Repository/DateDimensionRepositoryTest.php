<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/DateDimensionRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\DateDimension;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\DateDimensionRepository;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Resource\DateDimensionResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method DateDimensionResource getResource()
 * @method DateDimensionRepository getRepository()
 */
final class DateDimensionRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = DateDimension::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = DateDimensionRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = DateDimensionResource::class;
}
