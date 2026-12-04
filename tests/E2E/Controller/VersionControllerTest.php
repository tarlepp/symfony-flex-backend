<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/VersionControllerTest.php
 */

namespace App\Tests\E2E\Controller;

use App\Resource\LogRequestResource;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\JSON;
use PHPUnit\Framework\Attributes\TestDox;
use stdClass;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function file_get_contents;

final class VersionControllerTest extends WebTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /version` request returns `200`')]
    public function testThatVersionRouteReturns200(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/version');

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox("Test that `GET /version` request doesn't add request log row to database")]
    public function testThatVersionRouteDoesNotMakeRequestLog(): void
    {
        $resource = self::getContainer()->get(LogRequestResource::class);
        $expectedLogCount = $resource->count();

        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/version');

        self::assertSame($expectedLogCount, $resource->count());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `X-API-VERSION` header is added to response with expected value')]
    public function testThatApiVersionIsAddedToResponseHeaders(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/version');

        $response = $client->getResponse();
        $version = $response->headers->get('X-API-VERSION');

        self::assertNotNull($version);
        /** @var stdClass $composerJson */
        $composerJson = JSON::decode((string)file_get_contents(__DIR__ . '/../../../composer.json'));
        self::assertSame($composerJson->version, $version);
    }
}
