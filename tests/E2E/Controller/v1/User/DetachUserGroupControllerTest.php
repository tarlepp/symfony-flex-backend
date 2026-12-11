<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/User/DetachUserGroupControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\User;

use App\Tests\DataFixtures\ORM\LoadUserData;
use App\Tests\DataFixtures\ORM\LoadUserGroupData;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Tests\Utils\PhpUnitUtil;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function getenv;

final class DetachUserGroupControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/user';

    /**
     * @throws Throwable
     */
    #[Override]
    public static function tearDownAfterClass(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        PhpUnitUtil::loadFixtures($kernel);

        $kernel->shutdown();

        parent::tearDownAfterClass();
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `DELETE /v1/user/{id}/group/{id}` request returns `401` for non-logged in user')]
    public function testThatDetachUserGroupReturns401(): void
    {
        $userUuid = LoadUserData::$uuids['john-user'];
        $groupUuid = LoadUserGroupData::$uuids['Role-user'];

        $client = $this->getTestClient();
        $client->request(Request::METHOD_DELETE, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response, $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatDetachUserGroupReturns403')]
    #[TestDox('Test that `DELETE /v1/user/{id}/group/{id}` request returns `403` when using user `$u` + `$p`')]
    public function testThatDetachUserGroupReturns403(string $u, string $p): void
    {
        $userUuid = LoadUserData::$uuids['john-user'];
        $groupUuid = LoadUserGroupData::$uuids['Role-user'];

        $client = $this->getTestClient($u, $p);
        $client->request(Request::METHOD_DELETE, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response, $content);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `DELETE /v1/user/{id}/group/{id}` request returns `200` for root user')]
    public function testThatDetachUserGroupReturns200(): void
    {
        $userUuid = LoadUserData::$uuids['john-user'];
        $groupUuid = LoadUserGroupData::$uuids['Role-user'];

        $client = $this->getTestClient('john-root', 'password-root');
        $client->request(Request::METHOD_DELETE, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response, $content);
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatDetachUserGroupReturns403(): Generator
    {
        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john', 'password'];
            yield ['john-logged', 'password-logged'];
            yield ['john-api', 'password-api'];
            yield ['john-user', 'password-user'];
        }

        yield ['john-admin', 'password-admin'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe@test.com', 'password'];
            yield ['john.doe-logged@test.com', 'password-logged'];
            yield ['john.doe-api@test.com', 'password-api'];
            yield ['john.doe-user@test.com', 'password-user'];
        }

        yield ['john.doe-admin@test.com', 'password-admin'];
    }
}
