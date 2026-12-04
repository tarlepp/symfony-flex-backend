<?php
declare(strict_types = 1);

/**
 * /tests/Integration/AutoMapper/ApiKey/AutoMapperConfigurationTest.php
 */

namespace App\Tests\Integration\AutoMapper\User;

use App\AutoMapper\RestAutoMapperConfiguration;
use App\AutoMapper\User\AutoMapperConfiguration;
use App\AutoMapper\User\RequestMapper;
use App\DTO\User\UserCreate;
use App\DTO\User\UserPatch;
use App\DTO\User\UserUpdate;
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
        UserCreate::class,
        UserUpdate::class,
        UserPatch::class,
    ];
}
