<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Resource/DateDimensionResourceTest.php
 */

namespace App\Tests\Integration\Resource;

use App\Entity\DateDimension;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\BaseRepository;
use App\Repository\DateDimensionRepository;
use App\Resource\DateDimensionResource;
use App\Rest\RestResource;
use App\Tests\Integration\TestCase\ResourceTestCase;
use Override;

final class DateDimensionResourceTest extends ResourceTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityClass = DateDimension::class;

    /**
     * @var class-string<BaseRepository>
     */
    #[Override]
    protected string $repositoryClass = DateDimensionRepository::class;

    /**
     * @var class-string<RestResource>
     */
    #[Override]
    protected string $resourceClass = DateDimensionResource::class;
}
