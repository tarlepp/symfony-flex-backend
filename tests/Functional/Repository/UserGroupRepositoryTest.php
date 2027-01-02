<?php
declare(strict_types = 1);

/**
 * /tests/Functional/Repository/UserGroupRepositoryTest.php
 */

namespace App\Tests\Functional\Repository;

use App\Entity\UserGroup;
use App\Repository\UserGroupRepository;
use Doctrine\ORM\Query\Expr\Join;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;
use function array_map;

final class UserGroupRepositoryTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `processQueryBuilder` joins role so that it can be used in search, criteria and ordering')]
    public function testThatProcessQueryBuilderJoinsRole(): void
    {
        $repository = self::getContainer()->get(UserGroupRepository::class);

        $groups = $repository->findByAdvanced(
            [
                'role.id' => ['ROLE_ADMIN', 'ROLE_ROOT'],
            ],
            [
                'role.id' => 'DESC',
            ],
            search: [
                'or' => ['ROLE_'],
            ],
        );

        self::assertSame(
            ['Root users', 'Admin users'],
            array_map(static fn (UserGroup $group): string => $group->getName(), $groups),
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `processQueryBuilder` uses an inner join, because a user group always has a role')]
    public function testThatProcessQueryBuilderUsesInnerJoin(): void
    {
        self::assertSame([Join::INNER_JOIN], $this->getRoleJoinTypes(
            self::getContainer()->get(UserGroupRepository::class),
        ));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `processQueryBuilder` keeps the join that a caller has added with the `role` alias')]
    public function testThatProcessQueryBuilderKeepsRoleJoinFromCaller(): void
    {
        $repository = self::getContainer()->get(UserGroupRepository::class);

        $repository->addLeftJoin(['entity.role', 'role']);

        self::assertSame([Join::LEFT_JOIN], $this->getRoleJoinTypes($repository));
    }

    /**
     * @return array<int, string>
     */
    private function getRoleJoinTypes(UserGroupRepository $repository): array
    {
        $queryBuilder = $repository->createQueryBuilder();

        $repository->processQueryBuilder($queryBuilder);

        /** @var array<string, array<int, Join>> $joins */
        $joins = $queryBuilder->getDQLPart('join');

        return array_map(static fn (Join $join): string => $join->getJoinType(), $joins['entity'] ?? []);
    }
}
