<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Controller/v1/User/UserControllerTest.php
 */

namespace App\Tests\E2E\Controller\v1\User;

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
use function strtolower;

final class UserControllerTest extends WebTestCase
{
    private string $baseUrl = '/v1/user';

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/user` request returns `401` for non-logged in user')]
    public function testThatGetBaseRouteReturn401(): void
    {
        $client = $this->getTestClient();
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_UNAUTHORIZED, $response);

        self::assertJsonStringEqualsJsonString(
            '{"message":"JWT Token not found","code":401}',
            $content,
            "Response:\n" . (string)$response,
        );
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['', 6, 6, 1000, 0])]
    #[TestWith(['&limit=2', 2, 6, 2, 0])]
    #[TestWith(['&limit=4&offset=4', 2, 6, 4, 4])]
    #[TestWith(['&offset=100', 0, 6, 1000, 100])]
    #[TestWith(['&limit=0', 0, 6, 0, 0])]
    #[TestWith(['&limit=1&where={"username":["john","john-root"]}', 1, 2, 1, 0])]
    #[TestWith(['&limit=1&search=john-root', 1, 1, 1, 0])]
    #[TestDox('Test that `GET /v1/user?order=username$query` has $total as total count and $limit as limit in headers')]
    public function testThatFindActionReturnsPagingHeaders(
        string $query,
        int $items,
        int $total,
        int $limit,
        int $offset,
    ): void {
        $client = $this->getTestClient('john-root', 'password-root');
        $client->request('GET', $this->baseUrl . '?order=username' . $query, server: [
            'HTTP_ORIGIN' => 'http://localhost:4200',
        ]);

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        /** @var array<int, mixed> $content */
        $content = JSON::decode((string)$response->getContent(), true);

        self::assertCount($items, $content);

        $headers = [
            'X-Total-Count' => (string)$total,
            'X-Limit' => (string)$limit,
            'X-Max-Limit' => '1000',
            'X-Offset' => (string)$offset,
        ];
        $exposedHeaders = strtolower((string)$response->headers->get('Access-Control-Expose-Headers'));

        foreach ($headers as $name => $value) {
            self::assertSame($value, $response->headers->get($name), $name);
            self::assertStringContainsString(strtolower($name), $exposedHeaders);
        }
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `GET /v1/user` request returns `400` when limit is over the maximum')]
    public function testThatFindActionReturns400WhenLimitIsOverMaximum(): void
    {
        $client = $this->getTestClient('john-root', 'password-root');
        $client->request('GET', $this->baseUrl . '?limit=1001');

        $response = $client->getResponse();

        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertStringContainsString('maximum is 1000', (string)$response->getContent());
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderValidUsers')]
    #[TestDox('Test that `GET /v1/user/count` request returns expected response when using valid user `$u` + `$p`')]
    public function testThatCountActionReturnsExpected(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request('GET', $this->baseUrl . '/count');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString('{"count":6}', $content, "Response:\n" . (string)$response);
    }

    #[DataProvider('dataProviderTestThatCountActionReturnsExpectedForApiKeyUser')]
    #[TestDox(
        'Test that `GET /v1/user/count` request returns expected response when using API key token for `$r` role',
    )]
    public function testThatCountActionReturnsExpectedForApiKeyUser(string $r): void
    {
        $client = $this->getApiKeyClient($r);
        $client->request('GET', $this->baseUrl . '/count');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString('{"count":6}', $content, "Response:\n" . (string)$response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderInvalidUsers')]
    #[TestDox('Test that `GET /v1/user/count` request returns `403` when using invalid user `$u` + `$p`')]
    public function testThatCountActionReturns403ForInvalidUser(string $u, string $p): void
    {
        $client = $this->getTestClient($u, $p);
        $client->request('GET', $this->baseUrl . '/count');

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

    #[DataProvider('dataProviderTestThatCountActionReturns403ForInvalidApiKeyUser')]
    #[TestDox('Test that `GET /v1/user/count` request returns `403` when using API key token for `$role` role')]
    public function testThatCountActionReturns403ForInvalidApiKeyUser(string $role): void
    {
        $client = $this->getApiKeyClient($role);
        $client->request('GET', $this->baseUrl . '/count');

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
    #[DataProvider('dataProviderValidUsers')]
    #[TestDox('Test that `GET /v1/user` request returns expected when using valid user `$username` + `$password`')]
    public function testThatFindActionReturnsExpected(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertJson($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        /** @var array<mixed> $json */
        $json = JSON::decode($content);

        self::assertCount(6, $json, "Response:\n" . (string)$response);
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['in', 0])]
    #[TestWith(['notIn', 6])]
    public function testNumericStringListCriteriaKeepTheirValues(string $operator, int $count): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . '/count', [
            'where' => JSON::encode([
                'and' => [['entity.username', $operator, ['0', '0.5']]],
            ]),
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString(JSON::encode([
            'count' => $count,
        ]), $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatMalformedCriteriaReturns400')]
    public function testThatMalformedCriteriaReturns400(string $path, string $where, string $message): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . $path, [
            'where' => $where,
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertJsonStringEqualsJsonString(
            JSON::encode([
                'message' => $message,
                'code' => Response::HTTP_BAD_REQUEST,
                'status' => Response::HTTP_BAD_REQUEST,
            ]),
            $content,
        );
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['', '[]'])]
    #[TestWith(['/count', '{"count":0}'])]
    #[TestWith(['/ids', '[]'])]
    #[TestDox('Empty IN criteria return an empty result through the authenticated HTTP boundary')]
    public function testEmptyInCriteriaReturnEmptyResults(string $path, string $expected): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . $path, [
            'where' => '{"username":[]}',
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString($expected, $content);
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['', '{"or":"foo"}'])]
    #[TestWith(['/count', '{"or":[["foo"]]}'])]
    #[TestWith(['/ids', '{"and":[1]}'])]
    #[TestWith(['/count', '{"or":{"\u0000x":"foo"}}'])]
    #[TestDox('Malformed search groups return the standard HTTP 400 error envelope')]
    public function testMalformedSearchGroupsReturn400(string $path, string $search): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . $path, [
            'search' => $search,
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertJsonStringEqualsJsonString(JSON::encode([
            'message' => 'Search groups must be arrays of strings.',
            'code' => 0,
            'status' => Response::HTTP_BAD_REQUEST,
        ]), $content);
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['0'])]
    #[TestWith(['{"or":["0"]}'])]
    #[TestDox('The search term zero is not discarded at the HTTP boundary')]
    public function testZeroSearchTermIsPreserved(string $search): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl . '/count', [
            'search' => $search,
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertJsonStringEqualsJsonString('{"count":0}', $content);
    }

    /**
     * @param list<string> $expected
     *
     * @throws Throwable
     */
    #[TestWith(['{"and":["doe","admin"]}', ['john-admin']])]
    #[TestWith(['{"and":["doe","nope"]}', []])]
    #[TestWith(['{"and":["doe"],"or":["admin","root"]}', ['john-admin', 'john-root']])]
    #[TestDox('Search `$search` requires each `and` term to match at least one search column')]
    public function testThatAndSearchMatchesEachTermInAnyColumn(string $search, array $expected): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl, [
            'search' => $search,
            'order' => 'username',
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);
        self::assertSame($expected, array_column((array)JSON::decode($content, true), 'username'));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Several `populate` values add each requested serialization group to the response')]
    public function testThatMultiplePopulateValuesAreSupported(): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl, [
            'where' => '{"username":"john-root"}',
            'populate' => ['User.userGroups', 'UserGroup.name'],
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        /** @var array<int, array<string, mixed>> $users */
        $users = JSON::decode($content, true);

        self::assertCount(1, $users);
        self::assertSame('john-root', $users[0]['username']);
        self::assertSame(
            [
                [
                    'id' => '10000000-0000-1000-8000-000000000005',
                    'name' => 'Root users',
                ],
            ],
            $users[0]['userGroups'],
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Nested `populate` values return HTTP 400')]
    public function testThatNestedPopulateValuesReturn400(): void
    {
        $client = $this->getTestClient('john-admin', 'password-admin');
        $client->request('GET', $this->baseUrl, [
            'populate' => [['User.userGroups']],
        ]);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_BAD_REQUEST, $response);
        self::assertStringContainsString('Populate values must be strings.', $content);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderInvalidUsers')]
    #[TestDox('Test that `GET /v1/user` request returns 403 when using invalid user `$username` + `$password`')]
    public function testThatFindActionReturns403ForInvalidUser(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl);

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertResponseStatusCode(Response::HTTP_FORBIDDEN, $response, $content);
        self::assertJsonStringEqualsJsonString(
            '{"message":"Access denied.","code":0,"status":403}',
            $content,
            "Response:\n" . (string)$response,
        );
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderValidUsers')]
    #[TestDox('Test that `GET /v1/user/ids` request returns expected when using valid user `$username` + `$password`')]
    public function testThatIdsActionReturnExpected(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl . '/ids');

        $response = $client->getResponse();
        $content = $response->getContent();

        self::assertNotFalse($content);
        self::assertJson($content);
        self::assertResponseStatusCode(Response::HTTP_OK, $response);

        /** @var array<mixed> $json */
        $json = JSON::decode($content);

        self::assertCount(6, $json, "Response:\n" . (string)$response);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderInvalidUsers')]
    #[TestDox('Test that `GET /v1/user/ids` request returns `403` when using invalid user `$username` + `$password`')]
    public function testThatIdsActionReturns403ForInvalidUser(string $username, string $password): void
    {
        $client = $this->getTestClient($username, $password);
        $client->request('GET', $this->baseUrl . '/ids');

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
     * Shared by:
     * - testThatCountActionReturnsExpected
     * - testThatFindActionReturnsExpected
     * - testThatIdsActionReturnExpected
     *
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderValidUsers(): Generator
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
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatCountActionReturnsExpectedForApiKeyUser(): Generator
    {
        yield ['admin'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['root'];
        }
    }

    /**
     * @return Generator<string, array{string, string, string}>
     */
    public static function dataProviderTestThatMalformedCriteriaReturns400(): Generator
    {
        yield 'find expression filter key' => [
            '',
            JSON::encode([
                '(SELECT COUNT(r.id) FROM App\Entity\Role r)' => 0,
            ]),
            'Criteria fields must be identifier paths.',
        ];

        yield 'count subquery field' => [
            '/count',
            JSON::encode([
                'and' => [['(SELECT COUNT(r.id) FROM App\Entity\Role r)', 'gt', 0]],
            ]),
            'Criteria fields must be identifier paths.',
        ];

        yield 'ids nested expression field' => [
            '/ids',
            JSON::encode([
                'or' => [[
                    'and' => [['LOWER(entity.username)', 'eq', 'john-admin']],
                ]],
            ]),
            'Criteria fields must be identifier paths.',
        ];

        yield 'find scalar group' => ['', '{"and":"invalid"}', 'Criteria AND/OR groups must be arrays.'];

        yield 'count null list element' => [
            '/count',
            '{"id":[null]}',
            'Criteria list and range operands must be scalars or stringable objects.',
        ];

        yield 'ids invalid BETWEEN' => [
            '/ids',
            '{"and":[["entity.id","between",[1]]]}',
            'The BETWEEN operator requires exactly two indexed bounds.',
        ];
    }

    /**
     * Shared by:
     * - testThatCountActionReturns403ForInvalidUser
     * - testThatFindActionReturns403ForInvalidUser
     * - testThatIdsActionReturns403ForInvalidUser
     *
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderInvalidUsers(): Generator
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
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatCountActionReturns403ForInvalidApiKeyUser(): Generator
    {
        yield ['logged'];

        if (getenv('USE_ALL_USER_COMBINATIONS') === 'yes') {
            yield ['api'];
            yield ['user'];
        }
    }
}
