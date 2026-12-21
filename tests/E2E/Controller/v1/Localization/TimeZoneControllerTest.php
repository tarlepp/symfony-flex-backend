<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Localization/TimeZoneControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\Localization;

use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\JSON;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class TimeZoneControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/localization/timezone';

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatTimeZoneRouteDoesNotAllowOtherMethodThanGet')]
    #[TestDox('Test that `$method /v1/localization/timezone` request returns `405`')]
    public function testThatTimeZoneRouteDoesNotAllowOtherMethodThanGet(string $method): void
    {
        $client = $this->getTestClient();
        $client->request($method, $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_METHOD_NOT_ALLOWED, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/localization/timezone` request returns `200`')]
    public function testThatTimeZoneRouteReturns200(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/localization/timezone` request returns and array of timezones')]
    public function testThatTimeZoneRouteReturnsAnArrayOfTimeZones(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        /** @var array<mixed> $data */
        $data = JSON::decode((string)$response->getContent());

        self::assertNotEmpty($data);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/localization/timezone` request returns data as in expected structure')]
    public function testThatTimeZoneRouteReturnsDataAsInExpectedStructure(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);

        /** @var array<int, array<string, mixed>> $decoded */
        $decoded = JSON::decode($content, true);
        $timezone = $decoded[0];

        self::assertArrayHasKey('timezone', $timezone);
        self::assertArrayHasKey('identifier', $timezone);
        self::assertArrayHasKey('offset', $timezone);
        self::assertArrayHasKey('value', $timezone);
    }

    /**
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatTimeZoneRouteDoesNotAllowOtherMethodThanGet(): Generator
    {
        yield [Request::METHOD_PUT];
        yield [Request::METHOD_POST];
        yield [Request::METHOD_DELETE];
        yield [Request::METHOD_TRACE];
        yield [Request::METHOD_OPTIONS];
        yield [Request::METHOD_CONNECT];
        yield [Request::METHOD_PATCH];
    }
}
