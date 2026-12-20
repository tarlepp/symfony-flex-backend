<?php
declare(strict_types = 1);

/**
 * /tests/Unit/Utils/Tests/StringableArrayObjectTest.php
 */

namespace App\Tests\Unit\Utils\Tests;

use App\Tests\Utils\StringableArrayObject as StringableArray;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;

final class StringableArrayObjectTest extends KernelTestCase
{
    /**
     * @param StringableArray<string>|StringableArray<int>|StringableArray<bool>|StringableArray<null> $input
     */
    #[DataProvider('dataProviderTestThatCastingToStringReturnsExpected')]
    #[TestDox('Test that casting to string with `$input` input (array converted to JSON) returns `$expected`')]
    public function testThatCastingToStringReturnsExpected(StringableArray $input, string $expected): void
    {
        self::assertSame($expected, (string)$input);
    }

    /**
     * @return Generator<int, array{
     *     0: StringableArray<string>|StringableArray<int>|StringableArray<bool>|StringableArray<null>,
     *     1: string,
     * }>
     */
    public static function dataProviderTestThatCastingToStringReturnsExpected(): Generator
    {
        yield [
            new StringableArray([
                'test' => 'foo',
            ]),
            '{"test":"foo"}',
        ];

        yield [
            new StringableArray([
                'test' => 1,
            ]),
            '{"test":1}',
        ];

        yield [
            new StringableArray([
                'test' => false,
            ]),
            '{"test":false}',
        ];

        yield [
            new StringableArray([
                'test' => null,
            ]),
            '{"test":null}',
        ];
    }
}
