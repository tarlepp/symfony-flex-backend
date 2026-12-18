<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/User/AttachUserGroupControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\User;

use App\Tests\DataFixtures\ORM\LoadUserData;
use App\Tests\DataFixtures\ORM\LoadUserGroupData;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Tests\Utils\PhpUnitUtil;
use App\Utils\JSON;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function getenv;

final class AttachUserGroupControllerTest extends WebTestCase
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
    #[TestDox('Test that `POST /v1/user/{id}/group/{id}` request returns `401` for non-logged in user')]
    public function testThatAttachUserGroupReturns401(): void
    {
        $userUuid = LoadUserData::$uuids['john'];
        $groupUuid = LoadUserGroupData::$uuids['Role-root'];

        $client = $this->getTestClient();
        $client->request(Request::METHOD_POST, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response, $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatAttachUserGroupReturns403')]
    #[TestDox('Test that `POST /v1/user/{id}/group/{id}` request returns `403` when using invalid user `$u` + `$p`')]
    public function testThatAttachUserGroupReturns403(string $u, string $p): void
    {
        $userUuid = LoadUserData::$uuids['john'];
        $groupUuid = LoadUserGroupData::$uuids['Role-root'];

        $client = $this->getTestClient($u, $p);
        $client->request(Request::METHOD_POST, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response, $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatAttachUserGroupWorksAsExpected')]
    #[TestDox('Test that `POST /v1/user/{id}/group/{id}` request returns `$expectedStatus` when using root user')]
    public function testThatAttachUserGroupWorksAsExpected(int $expectedStatus): void
    {
        $userUuid = LoadUserData::$uuids['john'];
        $groupUuid = LoadUserGroupData::$uuids['Role-root'];

        $client = $this->getTestClient('john-root', 'password-root');
        $client->request(Request::METHOD_POST, $this->baseUrl . '/' . $userUuid . '/group/' . $groupUuid);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode($expectedStatus, $response);
        /** @var array<mixed> $decoded */
        $decoded = JSON::decode($content);
        self::assertCount(1, $decoded);
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatAttachUserGroupReturns403(): Generator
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

    /**
     * @return Generator<int, array{0: int}>
     */
    public static function dataProviderTestThatAttachUserGroupWorksAsExpected(): Generator
    {
        yield [Response::HTTP_CREATED];
        yield [Response::HTTP_OK];
    }
}
