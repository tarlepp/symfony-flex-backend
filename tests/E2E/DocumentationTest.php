<?php
declare(strict_types = 1);

/**
 * /tests/E2E/DocumentationTest.php
 */

namespace App\Tests\E2E;

use App\Tests\E2E\TestCase\WebTestCase;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class DocumentationTest extends WebTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /api/doc` request returns `200`')]
    public function testThatDocumentationUiWorks(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/api/doc');

        self::assertResponseStatusCode(Response::HTTP_OK, $client->getResponse());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /api/doc.json` request returns `200`')]
    public function testThatDocumentationJsonWorks(): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/api/doc.json');

        self::assertResponseStatusCode(Response::HTTP_OK, $client->getResponse());
    }
}
