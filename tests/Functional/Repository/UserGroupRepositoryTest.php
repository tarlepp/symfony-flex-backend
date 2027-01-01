<?php
declare(strict_types = 1);

/**
 * /tests/Functional/Repository/UserGroupRepositoryTest.php
 */

namespace App\Tests\Functional\Repository;

use App\Entity\UserGroup;
use App\Repository\UserGroupRepository;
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

        // An identical join from a caller must not be added twice
        $repository->addLeftJoin(['entity.role', 'role']);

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
    #[TestDox('Test that `processQueryBuilder` keeps an inner join that a caller has added with the `role` alias')]
    public function testThatProcessQueryBuilderKeepsRoleJoinFromCaller(): void
    {
        $repository = self::getContainer()->get(UserGroupRepository::class);

        $repository->addInnerJoin(['entity.role', 'role']);

        self::assertSame(1, $repository->countAdvanced([
            'role.id' => 'ROLE_ROOT',
        ]));
    }
}
