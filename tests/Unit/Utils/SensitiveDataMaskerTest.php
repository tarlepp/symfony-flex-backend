<?php
declare(strict_types = 1);

/**
 * /tests/Unit/Utils/SensitiveDataMaskerTest.php
 */

namespace App\Tests\Unit\Utils;

use App\Utils\SensitiveDataMasker;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\TestCase;
use function microtime;
use function str_repeat;

final class SensitiveDataMaskerTest extends TestCase
{
    private const string MASK = SensitiveDataMasker::MASK;

    #[DataProvider('dataProviderTestThatMaskContentReturnsExpected')]
    #[TestDox('Test that `maskContent` method returns `$expected` with input `$input`')]
    public function testThatMaskContentReturnsExpected(string $input, string $expected): void
    {
        self::assertSame($expected, $this->getMasker()->maskContent($input));
    }

    #[DataProvider('dataProviderTestThatMaskUrlReturnsExpected')]
    #[TestDox('Test that `maskUrl` method returns `$expected` with input `$input`')]
    public function testThatMaskUrlReturnsExpected(string $input, string $expected): void
    {
        self::assertSame($expected, $this->getMasker()->maskUrl($input));
    }

    #[TestDox('Test that `maskValues` method masks nested values and keeps other values as they are')]
    public function testThatMaskValuesReturnsExpected(): void
    {
        $input = [
            'PASSWORD' => [
                'nested' => 'secret',
            ],
            'token' => null,
            'items' => [
                1,
                true,
                [
                    'token' => 123,
                    'label' => 'keep',
                ],
            ],
            'where' => '{"token":"secret","label":"keep"}',
        ];

        self::assertSame(
            [
                'PASSWORD' => self::MASK,
                'token' => self::MASK,
                'items' => [
                    1,
                    true,
                    [
                        'token' => self::MASK,
                        'label' => 'keep',
                    ],
                ],
                'where' => '{"token":"' . self::MASK . '","label":"keep"}',
            ],
            $this->getMasker()->maskValues($input),
        );
    }

    #[TestDox('Test that input is not changed when there are no sensitive properties')]
    public function testThatInputIsNotChangedWithoutSensitiveProperties(): void
    {
        $masker = new SensitiveDataMasker([]);

        self::assertSame('{"password": "value"', $masker->maskContent('{"password": "value"'));
        self::assertSame('/path?password=value', $masker->maskUrl('/path?password=value'));
    }

    #[TestDox('Test that long whitespace is handled without slow pattern matching')]
    public function testThatLongWhitespaceIsHandled(): void
    {
        $content = 'a=' . str_repeat(' ', 1_000_000);
        $start = microtime(true);

        self::assertSame($content, $this->getMasker()->maskContent($content));
        self::assertLessThan(5, microtime(true) - $start);
    }

    #[TestDox('Test that repeated JSON like names are handled without deep recursion')]
    public function testThatRepeatedJsonLikeNamesAreHandled(): void
    {
        $content = str_repeat('[1=', 20_000);
        $start = microtime(true);

        self::assertSame($content, $this->getMasker()->maskContent($content));
        self::assertSame('/x?' . $content, $this->getMasker()->maskUrl('/x?' . $content));
        self::assertLessThan(5, microtime(true) - $start);
    }

    #[TestDox('Test that large malformed content is masked')]
    public function testThatLargeMalformedContentIsMasked(): void
    {
        $padding = str_repeat('a\\"', 500_000);
        $output = $this->getMasker()->maskContent('{"label":"' . $padding . '","password":"secret' . $padding);

        self::assertStringNotContainsString('secret', $output);
    }

    /**
     * @return Generator<string, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatMaskContentReturnsExpected(): Generator
    {
        $mask = self::MASK;

        yield 'empty' => ['', ''];
        yield 'plain text' => ['password reset for john', 'password reset for john'];
        yield 'JSON without sensitive values' => ['{ "label" : 1.0 }', '{ "label" : 1.0 }'];
        yield 'JSON scalar' => ['"foo"', '"foo"'];
        yield 'JSON keeps neighbors' => [
            '{"a":{},"password":"secret","b":[1.0,"ä/b"]}',
            '{"a":{},"password":"' . $mask . '","b":[1.0,"ä/b"]}',
        ];
        yield 'JSON with mixed case key' => ['{"Password":"secret"}', '{"Password":"' . $mask . '"}'];
        yield 'JSON with number' => ['{"password":123456}', '{"password":"' . $mask . '"}'];
        yield 'JSON with list' => ['{"token":["secret"]}', '{"token":"' . $mask . '"}'];
        yield 'JSON with quoted quote' => ['{"password":"sec\"ret","a":1}', '{"password":"' . $mask . '","a":1}'];
        yield 'JSON with escaped key' => ['{"p\u0061ssword":"secret"}', '{"password":"' . $mask . '"}'];
        yield 'JSON with duplicate key' => [
            '{"a":{"password":"secret"},"a":1}',
            '{"a":1}',
        ];
        yield 'JSON with large number' => [
            '{"id":12345678901234567890,"password":"secret"}',
            '{"id":"12345678901234567890","password":"' . $mask . '"}',
        ];
        yield 'JSON with property name as value' => [
            '{"type": "token", "id": 12345678901234567890}',
            '{"type": "token", "id": 12345678901234567890}',
        ];
        yield 'JSON with text value' => ['{"note":"[WIP] token: keep"}', '{"note":"[WIP] token: keep"}'];
        yield 'JSON with URL value' => ['{"url":"/x?token=secret"}', '{"url":"/x?token=' . $mask . '"}'];
        yield 'JSON with URL value that has nested name' => [
            '{"a":"/x?user[password]=secret","b":"/x?token[]=secret"}',
            '{"a":"/x?user[password]=' . $mask . '","b":"/x?token[]=' . $mask . '"}',
        ];
        yield 'JSON encoded twice' => [
            '"{\"password\":\"secret\"}"',
            '"{\"password\":\"' . $mask . '\"}"',
        ];
        yield 'JSON with prefixed keys' => [
            '{"access_token":"secret","user.password":"secret","accessToken":"secret"}',
            '{"access_token":"' . $mask . '","user.password":"' . $mask . '","accessToken":"' . $mask . '"}',
        ];
        yield 'broken JSON with prefixed key' => ['{"access_token":"secret"', '{"access_token":"' . $mask . '"'];
        yield 'JSON with similar key' => ['{"passwordHint":"keep"}', '{"passwordHint":"keep"}'];

        yield 'missing brace' => [
            '{"username":"john","password":"secret"',
            '{"username":"john","password":"' . $mask . '"',
        ];
        yield 'missing brace with neighbor' => [
            '{"password":"secret","label":"keep"',
            '{"password":"' . $mask . '","label":"keep"',
        ];
        yield 'unclosed string' => ['{"password":"sec ret, x', '{"password":"' . $mask . '"'];
        yield 'unescaped quote' => [
            '{"password":"sec"ret","label":"keep"}',
            '{"password":"' . $mask . '","label":"keep"}',
        ];
        yield 'missing comma' => ['{"password":"secret" "a":1}', '{"password":"' . $mask . '"'];
        yield 'missing colon' => ['{"password" "secret"}', '{"password":"' . $mask . '"'];
        yield 'unquoted value' => ['{"password": secret, x}', '{"password":"' . $mask . '"'];
        yield 'broken object value' => [
            '{"token":{"a":"secret","b":"secret"}',
            '{"token":"' . $mask . '"',
        ];
        yield 'single quotes' => ["{'password': 'secret'}", '{\'password\':"' . $mask . '"'];
        yield 'unquoted key' => ['{password: "secret"}', '{password:"' . $mask . '"'];
        yield 'line break' => ["{\"password\":\n\"sec\nret\"", '{"password":"' . $mask . '"'];
        yield 'two broken values' => [
            '{"password":"secret","token":"secret',
            '{"password":"' . $mask . '","token":"' . $mask . '"',
        ];
        yield 'broken JSON with similar key' => ['{"passwordHint":"keep"', '{"passwordHint":"keep"'];
        yield 'invalid UTF-8' => ["{\"password\":\"secret\xff\"}", '{"password":"' . $mask . '"'];

        yield 'byte order mark' => ["\xEF\xBB\xBF{\"password\":\"secret=\"}", "\xEF\xBB\xBF{\"password\":\"{$mask}\""];
        yield 'missing braces' => ['a: "b=", "password": "secret="', 'a: "b=", "password":"' . $mask . '"'];
        yield 'text before JSON' => ['payload {"password":"secret="}', 'payload {"password":"' . $mask . '"'];

        yield 'form' => ['username=john&password=secret&a=1', "username=john&password={$mask}&a=1"];
        yield 'form with encoded name' => ['p%61ssword=secret', "p%61ssword={$mask}"];
        yield 'form with nested name' => ['user%5BToken%5D=secret&b[]=1', "user%5BToken%5D={$mask}&b[]=1"];
        yield 'form with unencoded JSON' => [
            'a=1&data={"password":"a&secret"}',
            'a=1&data=%7B%22password%22%3A%22*** REPLACED ***%22%7D',
        ];
        yield 'form with unencoded JSON as name' => [
            'a=1&{"password":"a&secret"}',
            'a=1&%7B%22password%22%3A%22*** REPLACED ***%22%7D',
        ];
        yield 'form with quoted JSON' => [
            "data='{\"password\":\"secret\"}'",
            'data=%27%7B%22password%22%3A%22*** REPLACED ***%22',
        ];
        yield 'form with unencoded JSON after space' => [
            'data=+{"password":"a&secret"}',
            'data=%7B%22password%22%3A%22*** REPLACED ***%22%7D',
        ];
        yield 'form with unencoded JSON after text' => [
            'data=x{"password":"a&secret"}',
            'data=x%7B%22password%22%3A%22*** REPLACED ***%22',
        ];
        yield 'form with unencoded quotes' => ['a=say "hi"&b=2', 'a=say "hi"&b=2'];
        yield 'form value starting with quote' => ['a=1&password="secret', "a=1&password={$mask}"];
        yield 'form value starting with brace' => ['password={secret&a=1', "password={$mask}"];
        yield 'form value with quoted separator' => ['password="a&secret"&a=1', "password={$mask}"];
        yield 'form with prefixed name' => ['user.password=secret', "user.password={$mask}"];
        yield 'form with other separator' => [
            'a=1;password=secret',
            'a=1%3Bpassword%3D*** REPLACED ***',
        ];
        yield 'form with space in nested name' => ['user[ password]=secret', 'user[ password]:"' . $mask . '"'];
        yield 'form with equals sign in value' => ['password=sec=ret', "password={$mask}"];
    }

    /**
     * @return Generator<string, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatMaskUrlReturnsExpected(): Generator
    {
        $mask = self::MASK;

        yield 'no query' => ['http://localhost/token', 'http://localhost/token'];
        yield 'nothing sensitive' => ['/x?a=1&b', '/x?a=1&b'];
        yield 'sensitive' => ['/x?a=1&Token=secret&b=2', "/x?a=1&Token={$mask}&b=2"];
        yield 'sensitive without value' => ['/x?token', '/x?token'];
        yield 'nested' => ['/x?a[token][]=secret', "/x?a[token][]={$mask}"];
        yield 'second question mark' => ['/x?a=1?&token=secret', "/x?a=1?&token={$mask}"];
        yield 'JSON' => [
            '/x?where=%7B%22token%22%3A%22secret%22%2C%22a%22%3A1%7D',
            '/x?where=%7B%22token%22%3A%22*** REPLACED ***%22%2C%22a%22%3A1%7D',
        ];
        yield 'partly encoded JSON' => [
            '/x?where={%22token%22:%22secret%22}&a=1',
            '/x?where=%7B%22token%22%3A%22*** REPLACED ***%22%7D&a=1',
        ];
        yield 'JSON as a name' => [
            '/x?%7B%22token%22%3A%22secret%22%7D',
            '/x?%7B%22token%22%3A%22*** REPLACED ***%22%7D',
        ];
        yield 'nested URL with nested name' => [
            '/x?next=/y?user[token]=secret',
            '/x?next=%2Fy%3Fuser%5Btoken%5D%3D*** REPLACED ***',
        ];
        yield 'value starting with brace' => ['/x?token={secret', "/x?token={$mask}"];
        yield 'nested URL' => [
            '/x?next=%2Fy%3Ftoken%3Dsecret&a=1',
            '/x?next=%2Fy%3Ftoken%3D*** REPLACED ***&a=1',
        ];
        yield 'malformed JSON' => [
            '/x?where=%7B%22token%22%3A%22secret',
            '/x?where=%7B%22token%22%3A%22*** REPLACED ***%22',
        ];
    }

    private function getMasker(): SensitiveDataMasker
    {
        return new SensitiveDataMasker(['password', 'Token']);
    }
}
