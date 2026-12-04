<?php
declare(strict_types = 1);

/**
 * /tests/Integration/AutoMapper/ApiKey/AutoMapperConfigurationTest.php
 */

namespace App\Tests\Integration\AutoMapper\UserGroup;

use App\AutoMapper\RestAutoMapperConfiguration;
use App\AutoMapper\UserGroup\AutoMapperConfiguration;
use App\AutoMapper\UserGroup\RequestMapper;
use App\DTO\UserGroup\UserGroupCreate;
use App\DTO\UserGroup\UserGroupPatch;
use App\DTO\UserGroup\UserGroupUpdate;
use App\Tests\Integration\TestCase\RestRequestMapperConfigurationTestCase;
use Override;

final class AutoMapperConfigurationTest extends RestRequestMapperConfigurationTestCase
{
    /**
     * @var class-string<RestAutoMapperConfiguration>
     */
    #[Override]
    protected string $autoMapperConfiguration = AutoMapperConfiguration::class;

    /**
     * @var class-string
     */
    #[Override]
    protected string $requestMapper = RequestMapper::class;

    /**
     * @var array<int, class-string>
     */
    #[Override]
    protected static array $requestMapperClasses = [
        UserGroupCreate::class,
        UserGroupUpdate::class,
        UserGroupPatch::class,
    ];
}
