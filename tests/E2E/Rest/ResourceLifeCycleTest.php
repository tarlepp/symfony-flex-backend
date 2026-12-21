<?php
declare(strict_types = 1);

/**
 * /tests/E2E/Rest/ResourceLifeCycleTest.php
 */

namespace App\Tests\E2E\Rest;

use App\Enum\Role;
use App\Repository\RoleRepository;
use App\Resource\LogRequestResource;
use App\Tests\E2E\Rest\src\Resource\ResourceForLifeCycleTests;
use App\Tests\E2E\TestCase\WebTestCase;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;
use function sprintf;

final class ResourceLifeCycleTest extends WebTestCase
{
    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatModifiedEntityIsNotFlushedIfLifeCycleMethodThrowsAnException')]
    #[TestDox('Test that modified entity `$role` is not flushed if life cycle method throws exception')]
    public function testThatModifiedEntityIsNotFlushedIfLifeCycleMethodThrowsAnException(string $role): void
    {
        $client = $this->getTestClient();
        $client->request(Request::METHOD_GET, '/test_lifecycle_behaviour/' . $role);

        $response = $client->getResponse();
        $entity = $this->getRepository()
            ->findOneBy([
                'id' => $role,
            ]);

        self::assertNotNull($entity, sprintf('Role entity for id `%s` not found...', $role));
        self::assertResponseStatusCode(Response::HTTP_I_AM_A_TEAPOT, $response);
        self::assertSame('Description - ' . $role, $entity->getDescription());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A failed REST request is logged after termination without persisting the failed entity change')]
    public function testFailedRequestIsLoggedWithoutPersistingEntityChanges(): void
    {
        $client = $this->getTestClient();
        $logs = self::getContainer()->get(LogRequestResource::class)->getRepository();
        $path = '/test_lifecycle_behaviour/' . Role::ADMIN->value;
        $before = $logs->findBy([
            'path' => $path,
        ]);
        $beforeIds = [];
        foreach ($before as $entry) {
            $beforeIds[$entry->getId()] = true;
        }

        try {
            $client->request('GET', $path);
            self::assertResponseStatusCode(Response::HTTP_I_AM_A_TEAPOT, $client->getResponse());
            $logs = self::getContainer()->get(LogRequestResource::class)->getRepository();
            $added = [];
            foreach (
                $logs->findBy([
                    'path' => $path,
                ]) as $entry
            ) {
                if (!isset($beforeIds[$entry->getId()])) {
                    $added[] = $entry;
                }
            }

            self::assertCount(1, $added);
            self::assertSame(Response::HTTP_I_AM_A_TEAPOT, $added[0]->getStatusCode());
            self::assertTrue($added[0]->isMainRequest());
            self::assertSame(
                'Description - ' . Role::ADMIN->value,
                $this->getRepository()->find(Role::ADMIN->value)?->getDescription(),
            );
        } finally {
            $logs = self::getContainer()->get(LogRequestResource::class)->getRepository();
            foreach (
                $logs->findBy([
                    'path' => $path,
                ]) as $entry
            ) {
                if (!isset($beforeIds[$entry->getId()])) {
                    $logs->remove($entry);
                }
            }
        }
    }

    /**
     * @throws Throwable
     */
    private function getRepository(): RoleRepository
    {
        return self::getContainer()->get(ResourceForLifeCycleTests::class)->getRepository();
    }

    /**
     * @return Generator<int, array<int, string>>
     */
    public static function dataProviderTestThatModifiedEntityIsNotFlushedIfLifeCycleMethodThrowsAnException(): Generator
    {
        foreach (Role::cases() as $role) {
            yield [$role->value];
        }
    }
}
