<?php
declare(strict_types = 1);

namespace App\Tests\Functional\Repository;

use App\Repository\UserRepository;
use App\Tests\DataFixtures\ORM\LoadUserData;
use Doctrine\ORM\QueryBuilder;
use Doctrine\Persistence\ManagerRegistry;
use PHPUnit\Framework\Attributes\TestDox;
use RuntimeException;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;
use function array_map;

final class QueryCustomizationTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Queued joins and filters remain isolated between repository instances and are consumed once')]
    public function testQueuedCustomizationsAreIsolatedBetweenInstances(): void
    {
        /** @var ManagerRegistry $registry */
        $registry = self::getContainer()->get('doctrine');
        $first = new UserRepository($registry, 'test');
        $second = new UserRepository($registry, 'test');
        $first->addInnerJoin(['entity.userGroups', 'groups']);
        $first->addCallback(static function (QueryBuilder $queryBuilder): void {
            $queryBuilder->andWhere('entity.username = :username')->setParameter('username', 'john-admin');
        });
        $second->addCallback(static function (QueryBuilder $queryBuilder): void {
            $queryBuilder->andWhere('entity.username = :username')->setParameter('username', 'john');
        });

        self::assertSame([LoadUserData::$uuids['john']], array_map('strval', $second->findIds()));
        self::assertSame([LoadUserData::$uuids['john-admin']], array_map('strval', $first->findIds()));
        self::assertSame(6, $first->countAdvanced());
        self::assertSame(6, $second->countAdvanced());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A nested query consumes only new callbacks and the outer callbacks run once')]
    public function testNestedQueryDoesNotReplayOuterCallbacks(): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $outerCalls = 0;
        $nestedIds = [];

        $repository->addCallback(static function (QueryBuilder $queryBuilder) use (
            $repository,
            &$outerCalls,
            &$nestedIds,
        ): void {
            $outerCalls++;
            if ($outerCalls > 1) {
                throw new RuntimeException('An outer callback was replayed by the nested query.');
            }

            $repository->addCallback(static function (QueryBuilder $nested): void {
                $nested->andWhere('entity.username = :nested')->setParameter('nested', 'john');
            });
            $nestedIds = $repository->findIds();
            $queryBuilder->andWhere('entity.username = :outer')->setParameter('outer', 'john-admin');
        });

        self::assertSame([LoadUserData::$uuids['john-admin']], array_map('strval', $repository->findIds()));
        self::assertSame([LoadUserData::$uuids['john']], array_map('strval', $nestedIds));
        self::assertSame(1, $outerCalls);
        self::assertSame(6, $repository->countAdvanced());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A callback queued during processing is retained for the next query')]
    public function testCallbackQueuedDuringProcessingIsRetained(): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $repository->addCallback(static function (QueryBuilder $queryBuilder) use ($repository): void {
            $repository->addCallback(static function (QueryBuilder $next): void {
                $next->andWhere('entity.username = :next')->setParameter('next', 'john-admin');
            });
            $queryBuilder->andWhere('entity.username = :current')->setParameter('current', 'john');
        });

        self::assertSame([LoadUserData::$uuids['john']], array_map('strval', $repository->findIds()));
        self::assertSame([LoadUserData::$uuids['john-admin']], array_map('strval', $repository->findIds()));
        self::assertSame(6, $repository->countAdvanced());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A failing callback propagates its exception without replaying the consumed batch')]
    public function testFailingCallbackDoesNotReplayConsumedCallbacks(): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $laterCalls = 0;
        $repository->addCallback(static function (): void {
            throw new RuntimeException('Expected callback failure.');
        });
        $repository->addCallback(static function () use (&$laterCalls): void {
            $laterCalls++;
        });

        try {
            $repository->findIds();
            self::fail('Expected the callback exception to propagate.');
        } catch (RuntimeException $exception) {
            self::assertSame('Expected callback failure.', $exception->getMessage());
        }

        self::assertSame(6, $repository->countAdvanced());
        self::assertSame(0, $laterCalls);
    }
}
