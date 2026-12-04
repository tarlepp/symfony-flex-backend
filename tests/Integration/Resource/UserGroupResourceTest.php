<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Resource/UserGroupResourceTest.php
 */

namespace App\Tests\Integration\Resource;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\UserGroup;
use App\Repository\BaseRepository;
use App\Repository\UserGroupRepository;
use App\Resource\UserGroupResource;
use App\Rest\RestResource;
use App\Tests\Integration\TestCase\ResourceTestCase;
use Override;

final class UserGroupResourceTest extends ResourceTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityClass = UserGroup::class;

    /**
     * @var class-string<BaseRepository>
     */
    #[Override]
    protected string $repositoryClass = UserGroupRepository::class;

    /**
     * @var class-string<RestResource>
     */
    #[Override]
    protected string $resourceClass = UserGroupResource::class;
}
