<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Resource/HealthzResourceTest.php
 */

namespace App\Tests\Integration\Resource;

use App\Entity\Healthz;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\BaseRepository;
use App\Repository\HealthzRepository;
use App\Resource\HealthzResource;
use App\Rest\RestResource;
use App\Tests\Integration\TestCase\ResourceTestCase;
use Override;

final class HealthzResourceTest extends ResourceTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityClass = Healthz::class;

    /**
     * @var class-string<BaseRepository>
     */
    #[Override]
    protected string $repositoryClass = HealthzRepository::class;

    /**
     * @var class-string<RestResource>
     */
    #[Override]
    protected string $resourceClass = HealthzResource::class;
}
