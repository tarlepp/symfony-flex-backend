<?php
declare(strict_types = 1);

namespace App\Tests\Functional\Repository;

use App\Entity\User;
use App\Repository\UserRepository;
use App\Rest\RepositoryHelper;
use App\Rest\UuidTypeResolver;
use App\Tests\DataFixtures\ORM\LoadUserData;
use Doctrine\ORM\EntityManagerInterface;
use Doctrine\ORM\Query\QueryException;
use Doctrine\ORM\QueryBuilder;
use Doctrine\Persistence\ManagerRegistry;
use Generator;
use Monolog\Handler\TestHandler;
use Monolog\Logger;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use Psr\Log\LoggerInterface;
use RuntimeException;
use Stringable;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;
use function array_diff;
use function array_map;
use function array_values;
use function count;
use function strval;

final class QueryCustomizationTest extends KernelTestCase
{
    /**
     * @param list<string|int|float> $values
     * @param list<non-empty-string> $expectedUsernames
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestListCriteriaPreserveNumericValues')]
    public function testListCriteriaPreserveNumericValues(
        string $operator,
        array $values,
        array $expectedUsernames,
    ): void {
        $repository = self::getContainer()->get(UserRepository::class);
        $entityManager = self::getContainer()->get(EntityManagerInterface::class);
        $connection = $entityManager->getConnection();
        $firstNames = [
            'john' => '0012',
            'john-admin' => '12',
            'john-api' => '2.5',
            'john-logged' => '2',
            'john-root' => '9223372036854775808123',
            'john-user' => '9223372036854775808124',
        ];
        $connection->beginTransaction();

        try {
            foreach ($repository->findAll() as $user) {
                $user->setFirstName($firstNames[$user->getUsername()]);
                $entityManager->persist($user);
            }

            $entityManager->flush();

            $criteria = [
                'and' => [['entity.firstName', $operator, $values]],
            ];
            $users = $repository->findByAdvanced($criteria, [
                'username' => 'ASC',
            ]);
            $expectedIds = [];

            foreach ($expectedUsernames as $username) {
                $expectedIds[] = LoadUserData::$uuids[$username];
            }

            self::assertSame($expectedUsernames, array_map(
                static fn (User $user): string => $user->getUsername(),
                $users,
            ));
            self::assertSame(count($expectedUsernames), $repository->countAdvanced($criteria));
            self::assertEqualsCanonicalizing(
                $expectedIds,
                array_map(strval(...), $repository->findIds($criteria)),
            );
        } finally {
            $connection->rollBack();
        }
    }

    /**
     * @param array<array-key, mixed> $criteria
     * @param list<non-empty-string> $expectedUsernames
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestEmptyListCriteriaPreserveSetSemantics')]
    #[TestDox('Empty list criteria preserve set semantics across list, count, and ID queries')]
    public function testEmptyListCriteriaPreserveSetSemantics(array $criteria, array $expectedUsernames): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $users = $repository->findByAdvanced($criteria, [
            'username' => 'ASC',
        ]);
        $expectedIds = [];

        foreach ($expectedUsernames as $username) {
            $expectedIds[] = LoadUserData::$uuids[$username];
        }

        self::assertSame($expectedUsernames, array_map(
            static fn (User $user): string => $user->getUsername(),
            $users,
        ));
        self::assertSame(count($expectedUsernames), $repository->countAdvanced($criteria));
        self::assertEqualsCanonicalizing(
            $expectedIds,
            array_map(strval(...), $repository->findIds($criteria)),
        );
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['in'])]
    #[TestWith(['notIn'])]
    #[TestDox('Empty list criteria still reject unknown entity fields')]
    public function testEmptyListCriteriaRejectUnknownFields(string $operator): void
    {
        $queryBuilder = self::getContainer()->get(UserRepository::class)->createQueryBuilder('entity');
        self::getContainer()->get(RepositoryHelper::class)->processCriteria($queryBuilder, [
            'and' => [['entity.missingField', $operator, []]],
        ]);

        $this->expectException(QueryException::class);
        $this->expectExceptionMessageIsOrContains('has no field or association named missingField');

        $queryBuilder->getQuery()->getSQL();
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Repository scalar criteria use the configured logger for non-UUID type detection')]
    public function testRepositoryLogsScalarTypeFallback(): void
    {
        /** @var Logger $logger */
        $logger = self::getContainer()->get(LoggerInterface::class);
        $handler = new TestHandler();
        $logger->pushHandler($handler);

        try {
            $repository = self::getContainer()->get(UserRepository::class);
            $ids = $repository->findIds([
                'username' => 'john',
            ]);

            self::assertSame([LoadUserData::$uuids['john']], array_map(strval(...), $ids));
            self::assertTrue($handler->hasInfoRecords());
        } finally {
            $logger->popHandler();
        }
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Repository list criteria use the configured logger for non-UUID fallback')]
    public function testRepositoryLogsNonUuidListFallback(): void
    {
        /** @var Logger $logger */
        $logger = self::getContainer()->get(LoggerInterface::class);
        $handler = new TestHandler();
        $logger->pushHandler($handler);

        try {
            $repository = self::getContainer()->get(UserRepository::class);
            $ids = $repository->findIds([
                'username' => ['john'],
            ]);

            self::assertSame([LoadUserData::$uuids['john']], array_map(strval(...), $ids));
            self::assertTrue($handler->hasInfoRecords());
        } finally {
            $logger->popHandler();
        }
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Queued joins and filters remain isolated between repository instances and are consumed once')]
    public function testQueuedCustomizationsAreIsolatedBetweenInstances(): void
    {
        /** @var ManagerRegistry $registry */
        $registry = self::getContainer()->get('doctrine');
        $helper = self::getContainer()->get(RepositoryHelper::class);
        $resolver = self::getContainer()->get(UuidTypeResolver::class);
        $first = new UserRepository($registry, $helper, $resolver, 'test');
        $second = new UserRepository($registry, $helper, $resolver, 'test');
        $first->addInnerJoin(['entity.userGroups', 'groups']);
        $first->addCallback(static function (QueryBuilder $queryBuilder): void {
            $queryBuilder->andWhere('entity.username = :username')->setParameter('username', 'john-admin');
        });
        $second->addCallback(static function (QueryBuilder $queryBuilder): void {
            $queryBuilder->andWhere('entity.username = :username')->setParameter('username', 'john');
        });

        self::assertSame([LoadUserData::$uuids['john']], array_map(strval(...), $second->findIds()));
        self::assertSame([LoadUserData::$uuids['john-admin']], array_map(strval(...), $first->findIds()));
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

        self::assertSame([LoadUserData::$uuids['john-admin']], array_map(strval(...), $repository->findIds()));
        self::assertSame([LoadUserData::$uuids['john']], array_map(strval(...), $nestedIds));
        self::assertSame(1, $outerCalls);
        self::assertSame(6, $repository->countAdvanced());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Nested repository queries preserve outer criteria bindings for $operation with $operator')]
    #[TestWith(['find', 'eq'])]
    #[TestWith(['find', 'between'])]
    #[TestWith(['count', 'eq'])]
    #[TestWith(['count', 'between'])]
    #[TestWith(['ids', 'eq'])]
    #[TestWith(['ids', 'between'])]
    public function testNestedQueryPreservesOuterCriteriaBindings(string $operation, string $operator): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $helper = self::getContainer()->get(RepositoryHelper::class);
        $callback = static function (QueryBuilder $queryBuilder) use ($repository, $operator, $helper): void {
            $repository->countAdvanced();
            $helper->processCriteria($queryBuilder, [
                'and' => [['entity.firstName', $operator, $operator === 'between' ? ['John', 'John'] : 'John']],
            ]);
        };
        $repository->addCallback($callback);

        $criteria = [
            'username' => 'john-admin',
        ];

        if ($operation === 'count') {
            self::assertSame(1, $repository->countAdvanced($criteria));
        } elseif ($operation === 'ids') {
            self::assertSame(
                [LoadUserData::$uuids['john-admin']],
                array_map(strval(...), $repository->findIds($criteria)),
            );
        } else {
            $users = $repository->findByAdvanced($criteria);

            self::assertSame([LoadUserData::$uuids['john-admin']], array_map(
                static fn ($user): string => $user->getId(),
                $users,
            ));
        }
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Reentrant range operands preserve both bindings')]
    public function testReentrantRangeOperandPreservesBothBindings(): void
    {
        $repository = self::getContainer()->get(UserRepository::class);
        $bound = new readonly class($repository) implements Stringable {
            public function __construct(
                private UserRepository $repository,
            ) {
            }

            #[Override]
            public function __toString(): string
            {
                $this->repository->countAdvanced();

                return 'john-admin';
            }
        };

        $queryBuilder = $repository->createQueryBuilder('entity');

        RepositoryHelper::resetParameterCount();
        self::getContainer()->get(RepositoryHelper::class)->processCriteria($queryBuilder, [
            'and' => [['entity.username', 'between', [$bound, 'john-admin']]],
        ]);

        self::assertStringContainsString('entity.username BETWEEN ?1 AND ?2', $queryBuilder->getDQL());
        self::assertSame($bound, $queryBuilder->getParameter(1)?->getValue());
        self::assertSame('john-admin', $queryBuilder->getParameter(2)?->getValue());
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

        self::assertSame([LoadUserData::$uuids['john']], array_map(strval(...), $repository->findIds()));
        self::assertSame([LoadUserData::$uuids['john-admin']], array_map(strval(...), $repository->findIds()));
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

    /**
     * @return Generator<string, array{string, list<string|int|float>, list<non-empty-string>}>
     */
    public static function dataProviderTestListCriteriaPreserveNumericValues(): Generator
    {
        $allUsernames = ['john', 'john-admin', 'john-api', 'john-logged', 'john-root', 'john-user'];
        $cases = [
            'leading zeroes' => [['0012'], ['john']],
            'decimal string' => [['2.5'], ['john-api']],
            'decimal float' => [[2.5], ['john-api']],
            'large numeric string' => [['9223372036854775808123'], ['john-root']],
            'integer comparison' => [[12], ['john', 'john-admin']],
        ];

        foreach ($cases as $label => [$values, $expectedUsernames]) {
            yield $label . ' IN' => ['in', $values, $expectedUsernames];
            yield $label . ' NOT IN' => [
                'notIn',
                $values,
                array_values(array_diff($allUsernames, $expectedUsernames)),
            ];
        }
    }

    /**
     * @return Generator<string, array{array<array-key, mixed>, list<non-empty-string>}>
     */
    public static function dataProviderTestEmptyListCriteriaPreserveSetSemantics(): Generator
    {
        $allUsernames = ['john', 'john-admin', 'john-api', 'john-logged', 'john-root', 'john-user'];
        $emptyIn = ['entity.username', 'in', []];
        $emptyNotIn = ['entity.username', 'notIn', []];
        $john = ['entity.username', 'eq', 'john'];

        yield 'shorthand empty IN' => [[
            'username' => [],
        ], []];

        yield 'empty NOT IN' => [[
            'and' => [$emptyNotIn],
        ], $allUsernames];

        yield 'AND with empty IN' => [[
            'and' => [$john, $emptyIn],
        ], []];

        yield 'AND with empty NOT IN' => [[
            'and' => [$john, $emptyNotIn],
        ], ['john']];

        yield 'OR with empty IN' => [[
            'or' => [$john, $emptyIn],
        ], ['john']];

        yield 'OR with empty NOT IN' => [[
            'or' => [$john, $emptyNotIn],
        ], $allUsernames];

        yield 'true OR preserves outer restriction' => [[
            'username' => 'john',
            'or' => [['entity.username', 'eq', 'missing-user'], $emptyNotIn],
        ], ['john']];

        yield 'nested groups' => [[
            'and' => [
                [
                    'or' => [$emptyIn, $john],
                ],
                [
                    'or' => [$emptyNotIn, ['entity.username', 'eq', 'missing-user']],
                ],
            ],
        ], ['john']];

        yield 'nullable IN excludes NULL rows' => [[
            'username' => 'john',
            'and' => [
                ['entity.createdBy', 'isNull', null],
                ['entity.createdBy', 'in', []],
            ],
        ], []];

        yield 'nullable NOT IN includes NULL rows' => [[
            'username' => 'john',
            'and' => [
                ['entity.createdBy', 'isNull', null],
                ['entity.createdBy', 'notIn', []],
            ],
        ], ['john']];
    }
}
