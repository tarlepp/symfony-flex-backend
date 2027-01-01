<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Entity/LogRequestTest.php
 */

namespace App\Tests\Integration\Entity;

use App\Entity\ApiKey;
use App\Entity\LogRequest;
use App\Entity\User;
use App\Tests\Integration\TestCase\EntityTestCase;
use App\Tests\Utils\PhpUnitUtil;
use App\Tests\Utils\StringableArrayObject;
use App\Utils\SensitiveDataMasker;
use Doctrine\Common\Collections\ArrayCollection;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function array_key_exists;
use function in_array;
use function is_array;
use function is_object;
use function is_string;
use function sprintf;
use function ucfirst;

/**
 * @method LogRequest getEntity()
 */
final class LogRequestTest extends EntityTestCase
{
    /**
     * @var class-string<\App\Entity\Interfaces\EntityInterface>
     */
    #[Override]
    protected static string $entityName = LogRequest::class;

    /**
     * @noinspection PhpMissingParentCallCommonInspection
     */
    #[DataProvider('dataProviderEntityPropertiesWithoutReadOnlyFlag')]
    #[TestDox('No setter for `$property` property in read only entity - so cannot test this')]
    #[Override]
    public function testThatSetterOnlyAcceptSpecifiedType(
        ?string $property = null,
        ?string $type = null,
        ?array $meta = null,
    ): void {
        self::markTestSkipped('There is not setter in read only entity...');
    }

    /**
     * @noinspection PhpMissingParentCallCommonInspection
     */
    #[DataProvider('dataProviderEntityPropertiesWithoutReadOnlyFlag')]
    #[TestDox('No setter for `$property` property in read only entity - so cannot test this')]
    #[Override]
    public function testThatSetterReturnsInstanceOfEntity(
        ?string $property = null,
        ?string $type = null,
        ?array $meta = null,
    ): void {
        self::markTestSkipped('There is not setter in read only entity...');
    }

    /** @noinspection PhpMissingParentCallCommonInspection */
    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderEntityPropertiesWithoutReadOnlyFlag')]
    #[TestDox('Test that getter method for `$type $property` returns expected')]
    #[Override]
    public function testThatGetterReturnsExpectedValue(string $property, string $type, array $meta): void
    {
        $getter = 'get' . ucfirst($property);

        if (in_array($type, [PhpUnitUtil::TYPE_BOOL, PhpUnitUtil::TYPE_BOOLEAN], true)) {
            $getter = 'is' . ucfirst($property);
        }

        $logRequest = new LogRequest(
            [],
            Request::create(''),
            new Response('abcdefgh'),
            new User(),
            new ApiKey(),
        );

        /** @var array<array-key, mixed>|bool|int|object|string|null $value */
        $value = $logRequest->{$getter}();

        if (!(array_key_exists('columnName', $meta) || array_key_exists('joinColumns', $meta))) {
            $type = ArrayCollection::class;

            self::assertInstanceOf($type, $value);
        }

        $returnValue = match (true) {
            is_object($value) => $value::class,
            is_array($value) => 'array',
            default => $value,
        };

        $message = sprintf(
            'Getter \'%s\' for field \'%s\' did not return expected type \'%s\' return value was \'%s\'',
            $getter,
            $property,
            $type,
            is_string($returnValue) ? $returnValue : (string)$returnValue,
        );

        try {
            $method = $type === 'json' ? 'assertIsArray' : 'assertIs' . ucfirst($type);

            self::$method($value, $message);
        } catch (Throwable $error) {
            /**
             * @var class-string $type
             */
            self::assertInstanceOf($type, $value, $message . ' - ' . $error->getMessage());
        }
    }

    /**
     * @param StringableArrayObject<string> $properties
     * @param StringableArrayObject<string> $headers
     * @param StringableArrayObject<string> $expected
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatSensitiveDataIsCleaned')]
    #[TestDox('Test that sensitive data `$properties` from `$headers` is cleaned and output is expected `$expected`')]
    public function testThatSensitiveDataIsCleanedFromHeaders(
        StringableArrayObject $properties,
        StringableArrayObject $headers,
        StringableArrayObject $expected,
    ): void {
        $request = Request::create('');
        $request->headers->replace($headers->getArrayCopy());

        /** @var array<int, string> $propertiesArray */
        $propertiesArray = $properties->getArrayCopy();
        $logRequest = new LogRequest($propertiesArray, $request, new Response());

        self::assertSame($expected->getArrayCopy(), $logRequest->getHeaders());
    }

    /**
     * @param StringableArrayObject<string> $properties
     * @param StringableArrayObject<string> $parameters
     * @param StringableArrayObject<string> $expected
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatSensitiveDataIsCleaned')]
    #[TestDox('Test that sensitive data `$properties` from `parameters` is cleaned and output is expected `$expected`')]
    public function testThatSensitiveDataIsCleanedFromParameters(
        StringableArrayObject $properties,
        StringableArrayObject $parameters,
        StringableArrayObject $expected,
    ): void {
        $request = Request::create('', 'POST');
        /** @var array<string, mixed> $parametersArray */
        $parametersArray = $parameters->getArrayCopy();
        $request->request->replace($parametersArray);

        /** @var array<int, string> $propertiesArray */
        $propertiesArray = $properties->getArrayCopy();
        $logRequest = new LogRequest($propertiesArray, $request, new Response());

        self::assertSame($expected->getArrayCopy(), $logRequest->getParameters());
    }

    public function testThatSensitiveDataIsCleanedFromParametersWithIntegerKeys(): void
    {
        $request = Request::create('', 'POST');
        $parameters = [
            'password' => 'synthetic-secret',
            'items' => [
                'preserved',
                [
                    'PASSWORD' => 'nested-synthetic-secret',
                    'label' => 'preserved',
                ],
            ],
        ];
        $request->request->set('0', $parameters);

        $logRequest = new LogRequest(['password'], $request, new Response());

        self::assertSame([
            [
                'password' => '*** REPLACED ***',
                'items' => [
                    'preserved',
                    [
                        'PASSWORD' => '*** REPLACED ***',
                        'label' => 'preserved',
                    ],
                ],
            ],
        ], $logRequest->getParameters());
        self::assertSame($parameters, $request->request->all('0'));
    }

    #[TestDox('Test that URI with unencoded JSON is cleaned')]
    public function testThatUriWithUnencodedJsonIsCleaned(): void
    {
        $request = Request::create('http://localhost/path?where={"token":"a%26b&synthetic-secret"}');
        $request->server->set('REQUEST_URI', '/path?where={"token":"a&synthetic-secret"}');

        $logRequest = new LogRequest(['token'], $request, new Response());

        $expected = '/path?where=%7B%22token%22%3A%22*** REPLACED ***%22%7D';

        self::assertSame('http://localhost' . $expected, $logRequest->getUri());
        self::assertSame($expected, $logRequest->getQueryString());
    }

    /**
     * @param StringableArrayObject<string> $expected
     */
    #[DataProvider('dataProviderTestThatFormDataParametersAreCleaned')]
    #[TestDox('Test that parameters are `$expected` when form data content is `$content`')]
    public function testThatFormDataParametersAreCleaned(string $content, StringableArrayObject $expected): void
    {
        $request = Request::create('', 'POST', content: $content);
        $logRequest = new LogRequest(['password'], $request, new Response());

        self::assertSame($expected->getArrayCopy(), $logRequest->getParameters());
        self::assertStringNotContainsString('synthetic-secret', $logRequest->getContent());
        self::assertStringContainsString('*** REPLACED ***', $logRequest->getContent());
    }

    #[DataProvider('dataProviderTestThatParametersAreEmptyWhenContentIsNotStructured')]
    #[TestDox('Test that parameters are empty when content is `$content`')]
    public function testThatParametersAreEmptyWhenContentIsNotStructured(string $content): void
    {
        $request = Request::create('', 'POST', content: $content);

        self::assertSame([], new LogRequest(['password'], $request, new Response())->getParameters());
    }

    /**
     * @param StringableArrayObject<string> $expected
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatDetermineParametersWorksLikeExpected')]
    #[TestDox('Test that `determineParameters` method returns `$expected` when using `$content` as input')]
    public function testThatDetermineParametersWorksLikeExpected(string $content, StringableArrayObject $expected): void
    {
        $logRequest = new LogRequest([], Request::create(''), new Response());

        $request = Request::create('', 'GET', [], [], [], [], $content);

        self::assertSame(
            $expected->getArrayCopy(),
            PhpUnitUtil::callMethod($logRequest, 'determineParameters', [$request, new SensitiveDataMasker([])]),
        );
    }

    /**
     * @noinspection PhpMissingParentCallCommonInspection
     *
     * @throws Throwable
     */
    #[Override]
    protected function createEntity(): LogRequest
    {
        return new LogRequest([]);
    }

    /**
     * Shared by:
     * - testThatSensitiveDataIsCleanedFromHeaders
     * - testThatSensitiveDataIsCleanedFromParameters
     *
     * @return Generator<int, array{
     *      0: StringableArrayObject<string>,
     *      1: StringableArrayObject<string>,
     *      2: StringableArrayObject<string>,
     *  }>
     */
    public static function dataProviderTestThatSensitiveDataIsCleaned(): Generator
    {
        yield [
            new StringableArrayObject(['password']),
            new StringableArrayObject([
                'password' => 'password',
            ]),
            new StringableArrayObject([
                'password' => '*** REPLACED ***',
            ]),
        ];

        yield [
            new StringableArrayObject(['token']),
            new StringableArrayObject([
                'token' => 'secret token',
            ]),
            new StringableArrayObject([
                'token' => '*** REPLACED ***',
            ]),
        ];

        yield [
            new StringableArrayObject(['authorization']),
            new StringableArrayObject([
                'authorization' => 'authorization bearer',
            ]),
            new StringableArrayObject([
                'authorization' => '*** REPLACED ***',
            ]),
        ];

        yield [
            new StringableArrayObject(['cookie']),
            new StringableArrayObject([
                'cookie' => 'cookie',
            ]),
            new StringableArrayObject([
                'cookie' => '*** REPLACED ***',
            ]),
        ];

        yield [
            new StringableArrayObject([
                'password',
                'token',
                'authorization',
                'cookie',
            ]),
            new StringableArrayObject([
                'password' => 'password',
                'token' => 'secret token',
                'authorization' => 'authorization bearer',
                'cookie' => 'cookie',
            ]),
            new StringableArrayObject([
                'password' => '*** REPLACED ***',
                'token' => '*** REPLACED ***',
                'authorization' => '*** REPLACED ***',
                'cookie' => '*** REPLACED ***',
            ]),
        ];
    }

    /**
     * @return Generator<int, array{0: string, 1: StringableArrayObject<string>}>
     */
    public static function dataProviderTestThatDetermineParametersWorksLikeExpected(): Generator
    {
        yield [
            '{"foo":"bar"}',
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
        ];

        yield [
            'foo=bar',
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
        ];
    }

    /**
     * @return Generator<string, array{0: string, 1: StringableArrayObject<string>}>
     */
    public static function dataProviderTestThatFormDataParametersAreCleaned(): Generator
    {
        $json = '{"password":"*** REPLACED ***"}';

        yield 'JSON value with unencoded separator' => [
            'data={"password":"a&synthetic-secret"}',
            new StringableArrayObject([
                'data' => $json,
            ]),
        ];

        yield 'JSON as a name' => [
            '%7B%22password%22%3A%22synthetic-secret%22%7D=',
            new StringableArrayObject([
                $json => '',
            ]),
        ];

        yield 'HTML encoded separator' => [
            'a=1&amp;password=synthetic-secret',
            new StringableArrayObject([
                'a' => '1',
                'amp;password' => '*** REPLACED ***',
            ]),
        ];
    }

    /**
     * @return Generator<string, array{0: string}>
     */
    public static function dataProviderTestThatParametersAreEmptyWhenContentIsNotStructured(): Generator
    {
        yield 'malformed JSON object' => ['{"password":"synthetic-secret"'];
        yield 'malformed JSON list' => [' [{"password":"synthetic-secret"}'];
        yield 'JSON with byte order mark' => ["\xEF\xBB\xBF{\"password\":\"synthetic-secret==\"}"];
        yield 'JSON without braces' => ['username: "john", "password": "synthetic-secret=="'];
        yield 'JSON string' => ['"synthetic-secret"'];
        yield 'JSON number' => ['123'];
        yield 'plain text' => ['synthetic-secret'];
    }
}
