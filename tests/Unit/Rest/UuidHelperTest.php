<?php
declare(strict_types = 1);

/**
 * /tests/Unit/Rest/UuidHelperTest.php
 */

namespace App\Tests\Unit\Rest;

use App\Rest\UuidHelper;
use App\Rest\UuidTypeResolver;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Psr\Log\NullLogger;
use Ramsey\Uuid\Doctrine\UuidBinaryOrderedTimeType;
use Ramsey\Uuid\Doctrine\UuidBinaryType;
use Ramsey\Uuid\Exception\InvalidUuidStringException;
use Ramsey\Uuid\Uuid;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;

final class UuidHelperTest extends KernelTestCase
{
    #[TestDox('Test that `UuidHelper::getFactory` method returns always same instance of `UuidFactory`')]
    public function testThatGetFactoryReturnsSameInstance(): void
    {
        $factory = UuidHelper::getFactory();

        self::assertSame($factory, UuidHelper::getFactory());
        self::assertSame($factory, UuidHelper::getFactory());
        self::assertSame($factory, UuidHelper::getFactory());
    }

    #[DataProvider('dataProviderTestThatGetTypeReturnsExpected')]
    #[TestDox('UUID type resolution returns `$expected` when using `$value` as an input')]
    public function testThatGetTypeReturnsExpected(?string $expected, string $value): void
    {
        self::assertSame($expected, (new UuidTypeResolver(new NullLogger()))->getType($value));
    }

    #[TestDox('Test that `UuidHelper::getBytes` method throws expected exception with non UUID value')]
    public function testThatGetBytesThrowsAnExceptionWithNonUuidValue(): void
    {
        $this->expectException(InvalidUuidStringException::class);

        UuidHelper::getBytes('foobar');
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `UuidHelper::getBytes` method returns expected when using valid UUID value')]
    public function testThatGetBytesReturnsExpected(): void
    {
        $factory = UuidHelper::getFactory();
        $uuid = $factory->uuid1();

        self::assertSame($uuid->getBytes(), UuidHelper::getBytes($uuid->toString()));
    }

    /**
     * @return Generator<int, array{0: string|null, 1: string}>
     */
    public static function dataProviderTestThatGetTypeReturnsExpected(): Generator
    {
        yield [null, 'foo'];

        yield [UuidBinaryOrderedTimeType::NAME, UuidHelper::getFactory()->uuid1()->toString()];

        yield [UuidBinaryType::NAME, UuidHelper::getFactory()->uuid2(1)->toString()];

        yield [
            UuidBinaryType::NAME,
            UuidHelper::getFactory()->uuid3(Uuid::NAMESPACE_URL, 'https://www.github.com/tarlepp')->toString(),
        ];

        yield [UuidBinaryType::NAME, UuidHelper::getFactory()->uuid4()->toString()];

        yield [
            UuidBinaryType::NAME,
            UuidHelper::getFactory()->uuid5(Uuid::NAMESPACE_URL, 'https://www.github.com/tarlepp')->toString(),
        ];
    }
}
