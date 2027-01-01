<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Auth/LoginFailureTest.php
 */

namespace App\Tests\E2E\Controller\v1\Auth;

use App\Resource\LogLoginFailureResource;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Tests\Utils\PhpUnitUtil;
use App\Utils\JSON;
use DateTimeImmutable;
use DateTimeZone;
use Doctrine\DBAL\Connection;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\KernelBrowser;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class LoginFailureTest extends WebTestCase
{
    /**
     * Same value as `app.login_lock.max_failures` parameter in `config/services.yaml`
     */
    private const int MAX_FAILURES = 10;

    private string $baseUrl = '/v1/auth/get_token';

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
    #[TestDox('Test that `LogLoginFailure` entity is created when using valid user with invalid password')]
    public function testThatLogLoginFailureEntityIsCreated(): void
    {
        $client = static::createClient();

        $this->makeInvalidLoginRequest($client);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);

        /** @var LogLoginFailureResource $resource */
        $resource = static::getContainer()->get(LogLoginFailureResource::class);

        self::assertNotEmpty(
            $resource->find(),
            'Expected `LogLoginFailure` entity was not created',
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `LogLoginFailure` entries are reset after successfully login')]
    public function testThatLogLoginFailuresAreResetAfterSuccessfullyLogin(): void
    {
        $client = static::createClient();

        /** @var LogLoginFailureResource $resource */
        $resource = static::getContainer()->get(LogLoginFailureResource::class);

        self::assertNotEmpty(
            $resource->find(),
            'There are no any `LogLoginFailure` entries in database',
        );

        $this->makeValidLoginRequest($client);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertSame(
            [],
            $resource->find(),
            'There is `LogLoginFailure` entries in database, while there should not be any',
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that locked user gets same response with valid and invalid password')]
    public function testThatLockedUserCannotLogin(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeInvalidLoginRequests($client, self::MAX_FAILURES + 1);

        $invalidResponse = (string)$client->getResponse()->getContent();

        $this->makeValidLoginRequest($client);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
        self::assertSame('{"code":401,"message":"Invalid credentials."}', $response->getContent());
        self::assertSame($invalidResponse, $response->getContent());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that failures are counted together when user is identified in different ways')]
    public function testThatFailuresAreCountedTogether(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeInvalidLoginRequests($client, self::MAX_FAILURES - 2);
        $this->makeLoginRequest($client, 'john.doe@test.com', 'wrong-password');
        $this->makeLoginRequest($client, '20000000-0000-1000-8000-000000000001', 'wrong-password');
        $this->makeValidLoginRequest($client);

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $client->getResponse());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that user is not locked before maximum number of failures')]
    public function testThatUserIsNotLockedBeforeMaximumNumberOfFailures(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeInvalidLoginRequests($client, self::MAX_FAILURES - 1);
        $this->makeValidLoginRequest($client);

        self::assertResponseStatusCode(Response::HTTP_OK, $client->getResponse());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that login attempts do not extend the lock')]
    public function testThatLoginAttemptsDoNotExtendLock(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeInvalidLoginRequests($client, self::MAX_FAILURES + 2);

        self::assertSame([
            'john' => self::MAX_FAILURES,
        ], $this->getFailures());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that lock expires')]
    public function testThatLockExpires(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeInvalidLoginRequests($client, self::MAX_FAILURES);
        $this->getConnection()->executeStatement(
            'UPDATE log_login_failure SET timestamp = :timestamp',
            [
                'timestamp' => new DateTimeImmutable('-16 minutes', new DateTimeZone('UTC'))->format('Y-m-d H:i:s'),
            ],
        );
        $this->makeValidLoginRequest($client);

        self::assertResponseStatusCode(Response::HTTP_OK, $client->getResponse());
        self::assertSame([], $this->getFailures());
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatFailureIsStoredForTriedUser')]
    #[TestDox('Test that failure is stored for the tried user with username `$username` and query `$query`')]
    public function testThatFailureIsStoredForTriedUser(string $username, string $query): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeLoginRequest($client, $username, 'wrong-password', $query);

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $client->getResponse());
        self::assertSame([
            'john' => 1,
        ], $this->getFailures());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that failure is not stored for other user when tried user does not exist')]
    public function testThatFailureIsNotStoredForOtherUser(): void
    {
        $client = static::createClient();

        $this->clearFailures();
        $this->makeLoginRequest($client, 'not-a-real-user', 'wrong-password', '?username=john');

        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $client->getResponse());
        self::assertSame([], $this->getFailures());
    }

    /**
     * @return Generator<string, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatFailureIsStoredForTriedUser(): Generator
    {
        yield 'username' => ['john', ''];
        yield 'email' => ['john.doe@test.com', ''];
        yield 'UUID' => ['20000000-0000-1000-8000-000000000001', ''];
        yield 'other username in query' => ['john', '?username=not-a-real-user'];
    }

    /**
     * @throws Throwable
     */
    private function makeInvalidLoginRequests(KernelBrowser $client, int $count): void
    {
        for ($i = 0; $i < $count; $i++) {
            $this->makeInvalidLoginRequest($client);

            self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $client->getResponse());
        }
    }

    /**
     * @throws Throwable
     */
    private function makeInvalidLoginRequest(KernelBrowser $client): void
    {
        $this->makeLoginRequest($client, 'john', 'wrong-password');
    }

    /**
     * @throws Throwable
     */
    private function makeValidLoginRequest(KernelBrowser $client): void
    {
        $this->makeLoginRequest($client, 'john', 'password');
    }

    /**
     * @throws Throwable
     */
    private function makeLoginRequest(
        KernelBrowser $client,
        string $username,
        string $password,
        string $query = '',
    ): void {
        $server = [
            'CONTENT_TYPE' => 'application/json',
            'HTTP_X-Requested-With' => 'XMLHttpRequest',
        ];

        $content = JSON::encode([
            'username' => $username,
            'password' => $password,
        ]);

        $client->request('POST', $this->baseUrl . $query, server: $server, content: $content);
    }

    /**
     * @throws Throwable
     */
    private function clearFailures(): void
    {
        $this->getConnection()->executeStatement('DELETE FROM log_login_failure');
    }

    /**
     * @return array<string, int>
     *
     * @throws Throwable
     */
    private function getFailures(): array
    {
        /** @var array<string, int> $failures */
        $failures = $this->getConnection()->fetchAllKeyValue(
            'SELECT u.username, COUNT(*) FROM log_login_failure f INNER JOIN user u ON u.id = f.user_id '
            . 'GROUP BY u.username',
        );

        return $failures;
    }

    /**
     * @throws Throwable
     */
    private function getConnection(): Connection
    {
        return static::getContainer()->get(Connection::class);
    }
}
