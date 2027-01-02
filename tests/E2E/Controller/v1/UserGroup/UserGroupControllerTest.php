<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/UserGroup/v1/UserGroupControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\UserGroup;

use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\JSON;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function array_column;
use function getenv;

final class UserGroupControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/user_group';

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/user_group` request returns `401` for non-logged in user')]
    public function testThatGetBaseRouteReturn401(): void
    {
        $client = $this->getTestClient();
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetBaseRouteReturns403ForInvalidUser')]
    #[TestDox('Test that `GET /v1/user_group` request returns `403` when using invalid user `$u` + `$p`')]
    public function testThatGetBaseRouteReturns403ForInvalidUser(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response);
        self::assertJsonStringEqualsJsonString(
            '{"message":"Access denied.","code":0,"status":403}',
            $content,
            "Response:\n" . (string)$response,
        );
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetBaseRouteReturns200ForValidUser')]
    #[TestDox('Test that `GET /v1/user_group` request returns `200` when using valid user `$u` + `$p`')]
    public function testThatGetBaseRouteReturns200ForValidUser(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['', 'root', '["Root users"]'])]
    #[TestWith(['', 'ROLE_ADMIN', '["Admin users"]'])]
    #[TestWith(['/count', 'ROLE_ADMIN', '{"count":1}'])]
    #[TestWith(['/ids', 'ROLE_ADMIN', '["10000000-0000-1000-8000-000000000004"]'])]
    #[TestDox('Test that `GET /v1/user_group$path` request with search `$search` returns `$expected`')]
    public function testThatSearchMatchesNameAndRole(string $path, string $search, string $expected): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . $path, [
            'search' => $search,
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        if ($path === '') {
            $content = JSON::encode(array_column((array)JSON::decode($content, true), 'name'));
        }

        self::assertJsonStringEqualsJsonString($expected, $content);
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetBaseRouteReturns403ForInvalidUser(): Generator
    {
        yield ['john', 'password'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john-logged', 'password-logged'];
            yield ['john-api', 'password-api'];
            yield ['john-user', 'password-user'];
        }

        yield ['john.doe@test.com', 'password'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe-logged@test.com', 'password-logged'];
            yield ['john.doe-api@test.com', 'password-api'];
            yield ['john.doe-user@test.com', 'password-user'];
        }
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetBaseRouteReturns200ForValidUser(): Generator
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
