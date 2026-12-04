<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Role/InheritedRolesControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\Role;

use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\JSON;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function array_search;
use function array_slice;
use function getenv;

final class InheritedRolesControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/role';

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/role/ROLE_ADMIN/inherited` request returns `401` for non-logged in user')]
    public function testThatGetInheritedRoles401(): void
    {
        $client = $this->getTestClient();

        $client->request(Request::METHOD_GET, $this->baseUrl . '/ROLE_ADMIN/inherited');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response, $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetInheritedRoles403')]
    #[TestDox(
        'Test that `GET /v1/role/ROLE_ADMIN/inherited` request returns `403` when using invalid user `$u` + `$p`',
    )]
    public function testThatGetInheritedRoles403(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request(Request::METHOD_GET, $this->baseUrl . '/ROLE_ADMIN/inherited');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetInheritedRoles200')]
    #[TestDox('Test that `GET /v1/role/ROLE_ADMIN/inherited` request returns `200` when using valid user `$u` + `$p`')]
    public function testThatGetInheritedRoles200(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request(Request::METHOD_GET, $this->baseUrl . '/ROLE_ADMIN/inherited');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetInheritedRolesActionWorksAsExpected')]
    #[TestDox('Test that `GET /v1/role/{role}/inherited` request returns expected roles for valid user `$u` + `$p`')]
    public function testThatGetInheritedRolesActionWorksAsExpected(string $u, string $p): void
    {
        $roles = ['ROLE_ROOT', 'ROLE_ADMIN', 'ROLE_USER', 'ROLE_LOGGED'];

        $client = $this->getTestClient($u, $p);

        foreach ($roles as $role) {
            $offset = array_search($role, $roles, true);

            self::assertIsInt($offset);

            $expectedRoles = array_slice($roles, $offset);

            $client->request(Request::METHOD_GET, $this->baseUrl . '/' . $role . '/inherited');

            $response = $client->getResponse();
            $content = $response->getContent();

            self::assertNotFalse($content);
            self::assertResponseStatusCode(Response::HTTP_OK, $response, $content);
            self::assertJsonStringEqualsJsonString(JSON::encode($expectedRoles), $content);
        }
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetInheritedRoles403(): Generator
    {
        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john', 'password'];
            yield ['john-logged', 'password-logged'];
            yield ['john-api', 'password-api'];
        }

        yield ['john-user', 'password-user'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe@test.com', 'password'];
            yield ['john.doe-logged@test.com', 'password-logged'];
            yield ['john.doe-api@test.com', 'password-api'];
        }

        yield ['john.doe-user@test.com', 'password-user'];
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetInheritedRoles200(): Generator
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

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatGetInheritedRolesActionWorksAsExpected(): Generator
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
