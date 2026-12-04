<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/LogRequestRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\LogRequest;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\LogRequestRepository;
use App\Resource\LogRequestResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method LogRequestResource getResource()
 * @method LogRequestRepository getRepository()
 */
final class LogRequestRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = LogRequest::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = LogRequestRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = LogRequestResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'user',
        'apiKey',
    ];
}
