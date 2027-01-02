<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/ApiKey/ApiKeyControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\ApiKey;

use App\Tests\DataFixtures\ORM\LoadUserGroupData;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Tests\Utils\PhpUnitUtil;
use App\Utils\JSON;
use Doctrine\DBAL\Connection;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\KernelBrowser;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function getenv;
use function hash;
use function strtr;

final class ApiKeyControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/api_key';

    /**
     * @throws Throwable
     */
    #[Override]
    public static function tearDownAfterClass(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        // Remove the API keys that these tests created
        PhpUnitUtil::loadFixtures($kernel);

        $kernel->shutdown();

        parent::tearDownAfterClass();
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/api_key` request returns `401` for non-logged in user')]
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
    #[DataProvider('dataProviderTestThatFindActionWorksAsExpected')]
    #[TestDox('Test that `GET /v1/api_key` request returns `$e` with user `$u` + `$p`')]
    public function testThatFindActionWorksAsExpected(string $u, string $p, int $e): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode($e, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that token is only returned when API key is created, and only its hash is stored')]
    public function testThatTokenIsReturnedOnlyOnCreate(): void
    {
        $client = $this->getTestClient('john-root', 'password-root');

        $created = $this->createApiKey($client);
        $id = (string)$created['id'];
        $token = (string)$created['token'];

        self::assertMatchesRegularExpression('/^[a-zA-Z0-9]{40}$/', $token);
        self::assertNull($created['expiresAt']);
        self::assertResponseStatusCode(Response::HTTP_OK, $this->useToken($client, $token));

        foreach (
            [
                $this->sendJson($client, Request::METHOD_GET, '/' . $id),
                $this->sendJson($client, Request::METHOD_GET, ''),
                $this->sendJson($client, Request::METHOD_PATCH, '/' . $id, [
                    'description' => 'Patched',
                ]),
                $this->sendJson($client, Request::METHOD_PUT, '/' . $id, [
                    'description' => 'Updated',
                ]),
            ] as $response
        ) {
            self::assertResponseStatusCode(Response::HTTP_OK, $response);
            self::assertStringContainsString($id, (string)$response->getContent());
            self::assertStringNotContainsStringIgnoringCase('token', (string)$response->getContent());
        }

        $row = self::getContainer()->get(Connection::class)->fetchAssociative(
            'SELECT * FROM api_key WHERE token_hash = ?',
            [hash('sha256', $token)],
        );

        self::assertIsArray($row);
        self::assertNotContains($token, $row);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that token is case sensitive')]
    public function testThatTokenIsCaseSensitive(): void
    {
        $client = $this->getTestClient('john-root', 'password-root');

        $token = (string)$this->createApiKey($client)['token'];

        self::assertResponseStatusCode(Response::HTTP_OK, $this->useToken($client, $token));

        $response = $this->useToken($client, strtr(
            $token,
            'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ',
            'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz',
        ));

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that expired API key cannot be used, and that expiration can be changed and removed')]
    public function testThatExpiredApiKeyCannotBeUsed(): void
    {
        $client = $this->getTestClient('john-root', 'password-root');

        $created = $this->createApiKey($client, [
            'expiresAt' => '2100-01-01T02:00:00+02:00',
        ]);
        $path = '/' . (string)$created['id'];
        $token = (string)$created['token'];

        self::assertSame('2100-01-01T00:00:00+00:00', $created['expiresAt']);
        self::assertResponseStatusCode(Response::HTTP_OK, $this->useToken($client, $token));

        $this->sendJson($client, Request::METHOD_PATCH, $path, [
            'expiresAt' => '2020-01-01T00:00:00.000Z',
        ]);

        $response = $this->useToken($client, $token);

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
        self::assertJsonStringEqualsJsonString(
            '{"code":401,"message":"Invalid API key"}',
            (string)$response->getContent(),
        );

        $this->sendJson($client, Request::METHOD_PATCH, $path, [
            'expiresAt' => null,
        ]);

        self::assertResponseStatusCode(Response::HTTP_OK, $this->useToken($client, $token));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that invalid `expiresAt` value returns `400`')]
    public function testThatInvalidExpiresAtReturnsBadRequest(): void
    {
        $client = $this->getTestClient('john-root', 'password-root');

        $response = $this->sendJson($client, Request::METHOD_POST, '', [
            'description' => 'API key test',
            'expiresAt' => 'tomorrow',
        ]);

        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertStringContainsString('expiresAt', (string)$response->getContent());
    }

    /**
     * @param array<string, string|null> $data
     *
     * @return array<string, mixed>
     *
     * @throws Throwable
     */
    private function createApiKey(KernelBrowser $client, array $data = []): array
    {
        $response = $this->sendJson($client, Request::METHOD_POST, '', [
            'description' => 'API key test',
            'userGroups' => [LoadUserGroupData::$uuids['Role-admin']],
            ...$data,
        ]);

        self::assertResponseStatusCode(Response::HTTP_CREATED, $response);

        /** @var array<string, mixed> $created */
        $created = JSON::decode((string)$response->getContent(), true);

        return $created;
    }

    /**
     * @param array<string, array<int, string>|string|null>|null $data
     *
     * @throws Throwable
     */
    private function sendJson(KernelBrowser $client, string $method, string $path, ?array $data = null): Response
    {
        $client->request(
            $method,
            $this->baseUrl . $path,
            content: $data === null ? null : JSON::encode($data),
        );

        return $client->getResponse();
    }

    private function useToken(KernelBrowser $client, string $token): Response
    {
        $client->request(Request::METHOD_GET, '/v1/user/count', server: [
            'HTTP_AUTHORIZATION' => 'ApiKey ' . $token,
        ]);

        return $client->getResponse();
    }

    /**
     * @return Generator<int, array{0: string, 1: string, 2: int}>
     */
    public static function dataProviderTestThatFindActionWorksAsExpected(): Generator
    {
        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john', 'password', Response::HTTP_FORBIDDEN];
            yield ['john-api', 'password-api', Response::HTTP_FORBIDDEN];
            yield ['john-logged', 'password-logged', Response::HTTP_FORBIDDEN];
            yield ['john-user', 'password-user', Response::HTTP_FORBIDDEN];
        }

        yield ['john-admin', 'password-admin', Response::HTTP_FORBIDDEN];
        yield ['john-root', 'password-root', Response::HTTP_OK];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['john.doe@test.com', 'password', Response::HTTP_FORBIDDEN];
            yield ['john.doe-api@test.com', 'password-api', Response::HTTP_FORBIDDEN];
            yield ['john.doe-logged@test.com', 'password-logged', Response::HTTP_FORBIDDEN];
            yield ['john.doe-user@test.com', 'password-user', Response::HTTP_FORBIDDEN];
        }

        yield ['john.doe-admin@test.com', 'password-admin', Response::HTTP_FORBIDDEN];
        yield ['john.doe-root@test.com', 'password-root', Response::HTTP_OK];
    }
}
