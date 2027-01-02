<?php
declare(strict_types = 1);

/**
 * /tests/E2E/EventSubscriber/RequestLogSubscriberTest.php
 */

namespace App\Tests\E2E\EventSubscriber;

use App\Entity\LogRequest;
use App\Resource\LogRequestResource;
use App\Tests\E2E\TestCase\WebTestCase;
use App\Utils\SensitiveDataMasker;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Throwable;
use function array_diff_key;
use function array_values;
use function serialize;

final class RequestLogSubscriberTest extends WebTestCase
{
    private const string PATH = '/v1/auth/get_token';

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatStoredRequestLogDoesNotContainSecrets')]
    #[TestDox('Test that stored request log does not contain secrets from `$contentType` body `$content`')]
    public function testThatStoredRequestLogDoesNotContainSecrets(string $contentType, string $content): void
    {
        $client = $this->getTestClient();
        $before = $this->getLogs();

        $client->request(
            Request::METHOD_POST,
            self::PATH . '?token=synthetic-secret&visible=yes',
            server: [
                'CONTENT_TYPE' => $contentType,
            ],
            content: $content,
        );

        $added = array_values(array_diff_key($this->getLogs(), $before));

        self::assertCount(1, $added);

        $log = $added[0];
        $stored = [$log->getContent(), $log->getParameters(), $log->getUri(), $log->getQueryString()];

        self::assertStringNotContainsString('synthetic-secret', serialize($stored));
        self::assertStringContainsString('not-a-real-user', $log->getContent());
        self::assertStringContainsString(SensitiveDataMasker::MASK, $log->getContent());
        self::assertStringContainsString('token=' . SensitiveDataMasker::MASK, $log->getUri());
        self::assertStringContainsString('token=' . SensitiveDataMasker::MASK, (string)$log->getQueryString());
        self::assertStringContainsString('visible=yes', $log->getUri());
        self::assertStringContainsString('visible=yes', (string)$log->getQueryString());
    }

    /**
     * @return array<string, LogRequest>
     *
     * @throws Throwable
     */
    private function getLogs(): array
    {
        $entityManager = self::getContainer()->get(LogRequestResource::class)->getRepository()->getEntityManager();
        $entityManager->clear();

        $output = [];

        /** @var LogRequest $log */
        foreach (
            $entityManager->getRepository(LogRequest::class)->findBy([
                'path' => self::PATH,
            ]) as $log
        ) {
            $output[$log->getId()] = $log;
        }

        return $output;
    }

    /**
     * @return Generator<string, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatStoredRequestLogDoesNotContainSecrets(): Generator
    {
        yield 'valid JSON' => [
            'application/json',
            '{"username": "not-a-real-user", "password" : "synthetic-secret"}',
        ];

        yield 'malformed JSON' => [
            'application/json',
            '{"username": "not-a-real-user", "password": "synthetic-secret"',
        ];

        yield 'form data' => [
            'application/x-www-form-urlencoded',
            'username=not-a-real-user&password=synthetic-secret',
        ];
    }
}
