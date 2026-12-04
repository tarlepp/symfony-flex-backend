<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Integration/LogLoginRepositoryTest.php
 */

namespace App\Tests\Integration\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\LogLogin;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\LogLoginRepository;
use App\Resource\LogLoginResource;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\TestCase\RepositoryTestCase;
use Override;

/**
 * @method LogLoginResource getResource()
 * @method LogLoginRepository getRepository()
 */
final class LogLoginRepositoryTest extends RepositoryTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityName = LogLogin::class;

    /**
     * @var class-string<BaseRepositoryInterface>
     */
    #[Override]
    protected string $repositoryName = LogLoginRepository::class;

    /**
     * @var class-string<RestResourceInterface>
     */
    #[Override]
    protected string $resourceName = LogLoginResource::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected array $associations = [
        'user',
    ];
}
