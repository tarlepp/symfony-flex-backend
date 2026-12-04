<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/HealthzControllerTest.php
 */

namespace App\Tests\E2E\Controller;

use App\Resource\LogRequestResource;
use App\Tests\E2E\TestCase\WebTestCase;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class HealthzControllerTest extends WebTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /healthz` request returns `200`')]
    public function testThatHealthzRouteReturns200(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/healthz');

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox("Test that `GET /healthz` request doesn't add request log row to database")]
    public function testThatHealthzRouteDoesNotMakeRequestLog(): void
    {
        $resource = self::getContainer()->get(LogRequestResource::class);
        $expectedLogCount = $resource->count();

        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/healthz');

        self::assertSame($expectedLogCount, $resource->count());
    }
}
