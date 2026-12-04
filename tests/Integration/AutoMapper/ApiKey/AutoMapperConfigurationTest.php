<?php
declare(strict_types = 1);

/**
 * /tests/Integration/AutoMapper/ApiKey/AutoMapperConfigurationTest.php
 */

namespace App\Tests\Integration\AutoMapper\ApiKey;

use App\AutoMapper\ApiKey\AutoMapperConfiguration;
use App\AutoMapper\ApiKey\RequestMapper;
use App\AutoMapper\RestAutoMapperConfiguration;
use App\DTO\ApiKey\ApiKeyCreate;
use App\DTO\ApiKey\ApiKeyPatch;
use App\DTO\ApiKey\ApiKeyUpdate;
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
        ApiKeyCreate::class,
        ApiKeyUpdate::class,
        ApiKeyPatch::class,
    ];
}
