<?php
declare(strict_types = 1);

/**
 * /tests/E2E/EventSubscriber/BodySubscriberTest.php
 */

namespace App\Tests\E2E\EventSubscriber;

use App\Tests\DataFixtures\ORM\LoadUserData;
use App\Tests\E2E\TestCase\WebTestCase;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class BodySubscriberTest extends WebTestCase
{
    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatMalformedJsonBodyReturns400')]
    #[TestDox('Test that `$method $uri` request with malformed JSON body returns `400`')]
    public function testThatMalformedJsonBodyReturns400(
        string $method,
        string $uri,
        ?string $username = null,
        ?string $password = null,
    ): void {
        $client = $this->getTestClient($username, $password);
        $client->request(
            $method,
            $uri,
            server: [
                'CONTENT_TYPE' => 'application/json',
            ],
            content: '{"foo": bar}',
        );

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertSame(
            '{"message":"Request body is not valid JSON.","code":0,"status":400}',
            $response->getContent(),
        );
    }

    /**
     * @return Generator<int, array{0: string, 1: string, 2?: string, 3?: string}>
     */
    public static function dataProviderTestThatMalformedJsonBodyReturns400(): Generator
    {
        $userUri = '/v1/user/' . LoadUserData::$uuids['john'];

        yield [Request::METHOD_GET, '/healthz'];
        yield [Request::METHOD_POST, '/v1/auth/get_token'];
        yield [Request::METHOD_POST, '/v1/user', 'john-root', 'password-root'];
        yield [Request::METHOD_PUT, $userUri, 'john-root', 'password-root'];
        yield [Request::METHOD_PATCH, $userUri, 'john-root', 'password-root'];
    }
}
