<?php

declare(strict_types = 1);

/**
 * /tests/Unit/Utils/JSONTest.php.
 */

namespace App\Tests\Unit\Utils;

use App\Tests\Utils\StringableArrayObject;
use App\Utils\JSON;
use Generator;
use JsonException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use stdClass;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use function is_array;
use function iterator_to_array;
use function mb_convert_encoding;
use function serialize;

/**
 * Class JSONTest.
 */
final class JSONTest extends KernelTestCase
{
    /**
     * @throws JsonException
     */
    #[DataProvider('dataProviderTestThatEncodeWorksLikeExpected')]
    #[TestDox('Test that `JSON::encode` method returns `$expected` when using `$value` as input')]
    public function testThatEncodeWorksLikeExpected(mixed $value, mixed $expected): void
    {
        self::assertSame($expected, JSON::encode($value));
    }

    /**
     * @param StringableArrayObject<bool|string> $parameters
     *
     * @throws JsonException
     */
    #[DataProvider('dataProviderTestThatDecodeWorksLikeExpected')]
    #[TestDox('Test that `JSON::decode` method returns `$expected` when using `$parameters` as input')]
    public function testThatDecodeWorksLikeExpected(StringableArrayObject $parameters, mixed $expected): void
    {
        $arguments = iterator_to_array($parameters);
        self::assertIsString($arguments[0]);
        self::assertIsBool($arguments[1]);

        self::assertSame(
            serialize($expected),
            serialize(JSON::decode($arguments[0], $arguments[1])),
        );
    }

    /**
     * @throws JsonException
     */
    #[TestDox('Test that `JSON::encode` method throws exception when maximum stack depth exceeded')]
    public function testThatEncodeThrowsAnExceptionOnMaximumDepth(): void
    {
        $this->expectException(JsonException::class);
        $this->expectExceptionMessageIsOrContains('Maximum stack depth exceeded');

        $arguments = [
            [
                'foo' => [
                    'bar' => [
                        'foo' => [
                            'bar' => 'foo',
                        ],
                    ],
                ],
            ],
            0,
            3,
        ];

        JSON::encode(...$arguments);
    }

    /**
     * @throws JsonException
     */
    #[TestDox('Test that `JSON::decode` method throws exception when maximum stack depth exceeded')]
    public function testThatDecodeThrowsAnExceptionOnMaximumDepth(): void
    {
        $this->expectException(JsonException::class);
        $this->expectExceptionMessageIsOrContains('Maximum stack depth exceeded');

        $arguments = [
            '{"bar":"foo","foo":{"a":"foobar","b":{"c":2}}}',
            false,
            3,
        ];

        JSON::decode(...$arguments);
    }

    /**
     * @throws JsonException
     */
    #[DataProvider('dataProviderTestThatDecodeThrowsAnExceptionOnMalformedJson')]
    #[TestDox('Test that `JSON::decode` method throws an exception with malformed JSON: `$json`')]
    public function testThatDecodeThrowsAnExceptionOnMalformedJson(string $json): void
    {
        $this->expectException(JsonException::class);
        $this->expectExceptionMessageIsOrContains('Syntax error');

        JSON::decode($json);
    }

    /**
     * @throws JsonException
     */
    #[DataProvider('dataProviderTestThatEncodeThrowsAnExceptionOnInvalidUtfCharacters')]
    #[TestDox('Test that `JSON::decode` method throws an exception with invalid UTF characters in JSON: `$input`')]
    public function testThatEncodeThrowsAnExceptionOnInvalidUtfCharacters(string $input): void
    {
        $this->expectException(JsonException::class);
        $this->expectExceptionMessageIsOrContains('Malformed UTF-8 characters, possibly incorrectly encoded');

        JSON::encode($input);
    }

    /**
     * Data provider for 'testThatEncodeWorksLikeExpected'.
     *
     * @return Generator<int, array{0: mixed, 1: string}>
     */
    public static function dataProviderTestThatEncodeWorksLikeExpected(): Generator
    {
        yield [
            null,
            'null',
        ];

        yield [
            true,
            'true',
        ];

        yield [
            false,
            'false',
        ];

        yield [
            [
                'foo' => 'bar',
            ],
            '{"foo":"bar"}',
        ];

        // Create simple object for test
        $object = new stdClass();
        $object->bar = 'foo';
        $object->foo = new stdClass();
        $object->foo->a = 'foobar';
        $object->foo->b = 12;
        $object->foo->c = '12';
        $object->foo->d = true;

        yield [
            $object,
            '{"bar":"foo","foo":{"a":"foobar","b":12,"c":"12","d":true}}',
        ];
    }

    /**
     * Data provider for 'testThatDecodeWorksLikeExpected'.
     *
     * @return Generator<int, array{0: StringableArrayObject<bool|string>, 1: mixed}>
     */
    public static function dataProviderTestThatDecodeWorksLikeExpected(): Generator
    {
        /** @param array{0: mixed, 1: string} $data */
        $iterator = static fn (array $data): array => [
            new StringableArrayObject([$data[1], is_array($data[0])]),
            $data[0],
        ];

        foreach (self::dataProviderTestThatEncodeWorksLikeExpected() as $data) {
            yield $iterator($data);
        }
    }

    /**
     * Data provider for 'testThatDecodeThrowsAnExceptionOnMalformedJson'.
     *
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatDecodeThrowsAnExceptionOnMalformedJson(): Generator
    {
        yield ['{foo:bar}'];
        yield ["{'foo':'bar'}"];
        yield ['{"foo":bar}'];
        yield ['{"foo":}'];
    }

    /**
     * Data provider for 'testThatEncodeThrowsAnExceptionOnInvalidUtfCharacters'.
     *
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatEncodeThrowsAnExceptionOnInvalidUtfCharacters(): Generator
    {
        yield ["\xB1\x31"];

        $converted = mb_convert_encoding('{"data":"äöäö"}', 'ISO-8859-15', 'UTF8');

        /** @var non-empty-string $converted */
        yield [$converted];
    }
}
