<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/Auth/LoginThrottlingTest.php
 */

namespace App\Tests\E2E\Controller\v1\Auth;

use App\Resource\LogLoginFailureResource;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Tests\Utils\PhpUnitUtil;
use App\Utils\JSON;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\KernelBrowser;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function count;

final class LoginThrottlingTest extends WebTestCase
{
    private const string IP = '192.0.2.1';
    private const string OTHER_IP = '192.0.2.2';
    private const int MAX_FAILURES_PER_USERNAME = 5;
    private const int MAX_FAILURES_PER_IP = 25;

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

        // Remove the login failures that these tests stored
        PhpUnitUtil::loadFixtures($kernel);

        $kernel->shutdown();

        parent::tearDownAfterClass();
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatTooManyFailuresAreThrottled')]
    #[TestDox('Test that login with `$username` is throttled after too many failures, also with `$password` password')]
    public function testThatTooManyFailuresAreThrottled(string $username, string $password): void
    {
        $client = static::createClient();

        $this->makeFailedLogins($client, $username, self::MAX_FAILURES_PER_USERNAME);

        $response = $this->login($client, $username, $password, self::IP);

        self::assertResponseStatusCode(Response::HTTP_TOO_MANY_REQUESTS, $response);
        self::assertSame('60', $response->headers->get('Retry-After'));
        self::assertJsonStringEqualsJsonString(
            '{"code":429,"message":"Too many failed login attempts, please try again in 1 minute."}',
            (string)$response->getContent(),
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that throttled login message is translated')]
    public function testThatThrottledLoginMessageIsTranslated(): void
    {
        $client = static::createClient();

        $this->makeFailedLogins($client, 'unknown-user', self::MAX_FAILURES_PER_USERNAME);

        $response = $this->login($client, 'unknown-user', 'password', self::IP, 'fi');

        self::assertResponseStatusCode(Response::HTTP_TOO_MANY_REQUESTS, $response);
        self::assertJsonStringEqualsJsonString(
            JSON::encode([
                'code' => 429,
                'message' => 'Liian monta epäonnistunutta kirjautumisyritystä, yritä uudelleen 1 minuutin kuluttua.',
            ]),
            (string)$response->getContent(),
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that throttled login does not affect same user from another IP or another user from same IP')]
    public function testThatThrottlingIsLimitedToUsernameAndIp(): void
    {
        $client = static::createClient();

        $this->makeFailedLogins($client, 'john', self::MAX_FAILURES_PER_USERNAME);

        $response = $this->login($client, 'john', 'password', self::IP);
        self::assertResponseStatusCode(Response::HTTP_TOO_MANY_REQUESTS, $response);

        $response = $this->login($client, 'john-logged', 'password-logged', self::IP);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        $response = $this->login($client, 'john', 'password', self::OTHER_IP);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that too many failures from one IP are throttled, even when each username is used only once')]
    public function testThatTooManyFailuresFromOneIpAreThrottled(): void
    {
        $client = static::createClient();

        for ($i = 0; $i < self::MAX_FAILURES_PER_IP; $i++) {
            $this->makeFailedLogins($client, 'unknown-user-' . $i, 1);
        }

        $response = $this->login($client, 'john', 'password', self::IP);

        self::assertResponseStatusCode(Response::HTTP_TOO_MANY_REQUESTS, $response);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that throttled logins are not stored as login failures, which would lock the user')]
    public function testThatThrottledLoginsAreNotStoredAsLoginFailures(): void
    {
        $client = static::createClient();

        $this->makeFailedLogins($client, 'john-api', self::MAX_FAILURES_PER_USERNAME);

        /** @var LogLoginFailureResource $resource */
        $resource = static::getContainer()->get(LogLoginFailureResource::class);

        $expected = count($resource->find());

        $response = $this->login($client, 'john-api', 'password-api', self::IP);

        self::assertResponseStatusCode(Response::HTTP_TOO_MANY_REQUESTS, $response);
        self::assertCount($expected, $resource->find());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that successful logins are not counted and that those reset the failures of the username')]
    public function testThatSuccessfulLoginsAreNotCounted(): void
    {
        $client = static::createClient();

        $this->makeFailedLogins($client, 'john', self::MAX_FAILURES_PER_USERNAME - 1);

        for ($i = 0; $i <= self::MAX_FAILURES_PER_IP; $i++) {
            $response = $this->login($client, 'john', 'password', self::IP);

            self::assertResponseStatusCode(Response::HTTP_OK, $response);
        }

        $this->makeFailedLogins($client, 'john', self::MAX_FAILURES_PER_USERNAME);
    }

    /**
     * @throws Throwable
     */
    private function makeFailedLogins(KernelBrowser $client, string $username, int $count): void
    {
        for ($i = 0; $i < $count; $i++) {
            $response = $this->login($client, $username, 'wrong-password', self::IP);

            self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);
        }
    }

    /**
     * @throws Throwable
     */
    private function login(
        KernelBrowser $client,
        string $username,
        string $password,
        string $ip,
        string $language = 'en',
    ): Response {
        $server = [
            'CONTENT_TYPE' => 'application/json',
            'HTTP_ACCEPT_LANGUAGE' => $language,
            'REMOTE_ADDR' => $ip,
        ];

        $content = JSON::encode([
            'username' => $username,
            'password' => $password,
        ]);

        $client->request(Request::METHOD_POST, $this->baseUrl, server: $server, content: $content);

        return $client->getResponse();
    }

    /**
     * @return Generator<string, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatTooManyFailuresAreThrottled(): Generator
    {
        yield 'existing user with correct password' => ['john-user', 'password-user'];
        yield 'unknown user' => ['unknown-user', 'wrong-password'];
    }
}
