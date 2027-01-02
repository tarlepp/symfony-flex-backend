<?php
declare(strict_types = 1);

/**
 * /tests/Unit/Entity/ApiKeyTest.php
 */

namespace App\Tests\Unit\Entity;

use App\Entity\ApiKey;
use App\Enum\Role;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use function hash;
use function strlen;

final class ApiKeyTest extends KernelTestCase
{
    #[TestDox('Test that token and its hash are generated on creation of ApiKey entity')]
    public function testThatTokenIsGenerated(): void
    {
        $apiKey = new ApiKey();
        $token = (string)$apiKey->getToken();

        self::assertSame(40, strlen($token));
        self::assertSame(hash('sha256', $token), $apiKey->getTokenHash());
    }

    #[TestDox('Test that `generateToken` method changes both token and its hash')]
    public function testThatGenerateTokenChangesTokenAndHash(): void
    {
        $apiKey = new ApiKey();
        $token = $apiKey->getToken();
        $hash = $apiKey->getTokenHash();

        $apiKey->generateToken();

        self::assertNotSame($token, $apiKey->getToken());
        self::assertNotSame($hash, $apiKey->getTokenHash());
    }

    #[TestDox('Test that ApiKey entity has `ROLE_API` role')]
    public function testThatGetRolesContainsExpectedRole(): void
    {
        self::assertContainsEquals(Role::API->value, new ApiKey()->getRoles());
    }
}
