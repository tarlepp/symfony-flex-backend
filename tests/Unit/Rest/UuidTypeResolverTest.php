<?php
declare(strict_types = 1);

/**
 * /tests/Unit/Rest/UuidTypeResolverTest.php
 */

namespace App\Tests\Unit\Rest;

use App\Rest\UuidTypeResolver;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\TestCase;
use Psr\Log\LoggerInterface;
use Ramsey\Uuid\Doctrine\UuidBinaryOrderedTimeType;
use Ramsey\Uuid\Doctrine\UuidBinaryType;

final class UuidTypeResolverTest extends TestCase
{
    #[DataProvider('validUuidTypes')]
    #[TestDox('UUID $value resolves to $expected without logging a conversion failure')]
    public function testValidUuidResolvesWithoutLogging(string $value, string $expected): void
    {
        $logger = $this->createMock(LoggerInterface::class);
        $logger->expects($this->never())->method('info');

        self::assertSame($expected, new UuidTypeResolver($logger)->getType($value));
    }

    #[TestDox('A non-UUID value logs its conversion failure and uses the default DBAL type')]
    public function testNonUuidUsesDefaultTypeAndLogs(): void
    {
        $logger = $this->createMock(LoggerInterface::class);
        $logger->expects($this->once())->method('info')->with(
            self::callback(static fn (string $message): bool => $message !== ''),
        );

        self::assertNull(new UuidTypeResolver($logger)->getType('not-a-uuid'));
    }

    /**
     * @return iterable<string, array{string, string}>
     */
    public static function validUuidTypes(): iterable
    {
        yield 'version 1' => ['f47ac10b-58cc-11cf-a447-001122334455', UuidBinaryOrderedTimeType::NAME];
        yield 'version 4' => ['12345678-1234-4234-9234-123456789abc', UuidBinaryType::NAME];
    }
}
