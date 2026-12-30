<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Role/RoleControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\Role;

use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\JSON;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function getenv;

final class RoleControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/role';

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/role` request returns `401` for non-logged in user')]
    public function testThatGetBaseRouteReturn401(): void
    {
        $client = $this->getTestClient();
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetBaseRouteReturn403')]
    #[TestDox('Test that `GET /v1/role` request returns `403` when using invalid user `$username` + `$password`')]
    public function testThatGetBaseRouteReturn403(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetBaseRouteReturn200')]
    #[TestDox('Test that `GET /v1/role` request returns `200` when using valid user `$username` + `$password`')]
    public function testThatGetBaseRouteReturn200(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestWith([''])]
    #[TestWith(['/count'])]
    public function testThatSubqueryFieldsReturn400(string $path): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . $path, [
            'where' => JSON::encode([
                'and' => [['(SELECT COUNT(r.id) FROM App\Entity\Role r)', 'gt', 0]],
            ]),
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertJsonStringEqualsJsonString(JSON::encode([
            'message' => 'Criteria fields must be identifier paths.',
            'code' => Response::HTTP_BAD_REQUEST,
            'status' => Response::HTTP_BAD_REQUEST,
        ]), $content);
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['{"id":"ROLE_ADMIN"}'])]
    #[TestWith(['{"and":[["entity.id","eq","ROLE_ADMIN"]]}'])]
    public function testThatIdentifierFieldFiltersStillMatch(string $where): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . '/count', [
            'where' => $where,
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString('{"count":1}', $content);
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetBaseRouteReturn403(): Generator
    {
        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john', 'password'];
            yield ['john-api', 'password-api'];
            yield ['john-logged', 'password-logged'];
        }

        yield ['john-user', 'password-user'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe@test.com', 'password'];
            yield ['john.doe-api@test.com', 'password-api'];
            yield ['john.doe-logged@test.com', 'password-logged'];
        }

        yield ['john.doe-user@test.com', 'password-user'];
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetBaseRouteReturn200(): Generator
    {
        yield ['john-admin', 'password-admin'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john-root', 'password-root'];
        }

        yield ['john.doe-admin@test.com', 'password-admin'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe-root@test.com', 'password-root'];
        }
    }
}
