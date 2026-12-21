<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Localization/LocaleControllerTest.php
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

final class LocaleControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/localization/locale';

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatLocaleRouteDoesNotAllowOtherMethodThanGet')]
    #[TestDox('Test that `$method /v1/localization/locale` request returns `405`')]
    public function testThatLocaleRouteDoesNotAllowOtherMethodThanGet(string $method): void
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
    #[TestDox('Test that `GET /v1/localization/locale` request returns `200`')]
    public function testThatLocaleRouteReturns200(): void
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
    #[TestDox('Test that `GET /v1/localization/locale` request returns expected count of locales (2)')]
    public function testThatLocaleRouteReturnsExpectedNumberOfLocales(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        /** @var array<mixed> $decoded */
        $decoded = JSON::decode($content);
        self::assertCount(2, $decoded);
    }

    /**
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatLocaleRouteDoesNotAllowOtherMethodThanGet(): Generator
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
