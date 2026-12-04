<?php
declare(strict_types = 1);

/**
 * /tests/Functional/Repository/UserRepositoryTest.php
 */

namespace App\Tests\Functional\Repository;

use App\Entity\User;
use App\Repository\UserRepository;
use App\Rest\Interfaces\SearchTermInterface;
use App\Tests\Utils\PhpUnitUtil;
use InvalidArgumentException;
use Override;
use PHPUnit\Framework\Attributes\Depends;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;
use function array_fill;
use function array_map;
use function count;

final class UserRepositoryTest extends KernelTestCase
{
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
    public function testThatCountAdvancedReturnsExpected(): void
    {
        self::assertSame(6, $this->getRepository()->countAdvanced());
    }

    /**
     * @throws Throwable
     */
    public function testThatFindByAdvancedReturnsExpected(): void
    {
        $users = $this->getRepository()
            ->findByAdvanced([
                'username' => 'john',
            ]);

        self::assertCount(1, $users);
    }

    /**
     * @throws Throwable
     */
    public function testThatFindByAdvancedAppliesLimitAndOffset(): void
    {
        $users = $this->getRepository()
            ->findByAdvanced([], limit: 2, offset: 1);

        self::assertCount(2, $users);
    }

    /**
     * @throws Throwable
     */
    public function testThatFindByAdvancedRejectsNegativeOffsetWithPositiveLimit(): void
    {
        $this->expectException(InvalidArgumentException::class);
        $this->expectExceptionMessageMatches('/^firstResult must be greater than or equal to 0\.$/');

        $this->getRepository()->findByAdvanced([], limit: 2, offset: -1);
    }

    /**
     * @throws Throwable
     */
    public function testThatFindByAdvancedReturnsEmptyArrayForNonPositiveLimit(): void
    {
        foreach ([0, -1] as $limit) {
            self::assertSame([], $this->getRepository()->findByAdvanced([], limit: $limit));
        }
    }

    public function testThatFindIdsReturnsExpected(): void
    {
        self::assertCount(
            5,
            $this->getRepository()
                ->findIds(
                    [],
                    [
                        SearchTermInterface::OPERAND_OR => 'john-',
                    ],
                ),
        );
    }

    /**
     * @throws Throwable
     */
    public function testThatIsUsernameAvailableMethodReturnsExpected(): void
    {
        $iterator = static fn (User $user, bool $expected): array => [
            $expected,
            $user->getUsername(),
            $expected ? $user->getId() : null,
        ];

        $users = $this->getRepository()
            ->findAll();

        $data = [
            ...array_map($iterator, $users, array_fill(0, count($users), true)),
            ...array_map($iterator, $users, array_fill(0, count($users), false)),
        ];

        foreach ($data as $set) {
            [$expected, $username, $id] = $set;

            self::assertSame($expected, $this->getRepository()->isUsernameAvailable($username, $id));
        }
    }

    /**
     * @throws Throwable
     */
    public function testThatIsEmailAvailableMethodReturnsExpected(): void
    {
        $iterator = static fn (User $user, bool $expected): array => [
            $expected,
            $user->getEmail(),
            $expected ? $user->getId() : null,
        ];

        $users = $this->getRepository()
            ->findAll();

        $data = [
            ...array_map($iterator, $users, array_fill(0, count($users), true)),
            ...array_map($iterator, $users, array_fill(0, count($users), false)),
        ];

        foreach ($data as $set) {
            [$expected, $email, $id] = $set;

            self::assertSame($expected, $this->getRepository()->isEmailAvailable($email, $id));
        }
    }

    /**
     * @throws Throwable
     */
    #[Depends('testThatIsUsernameAvailableMethodReturnsExpected')]
    #[Depends('testThatIsEmailAvailableMethodReturnsExpected')]
    public function testThatResetMethodDeletesAllRecords(): void
    {
        self::assertSame(6, $this->getRepository()->countAdvanced());
        self::assertSame(6, $this->getRepository()->reset());
        self::assertSame(0, $this->getRepository()->countAdvanced());
    }

    /**
     * @throws Throwable
     *
     * @psalm-suppress MixedReturnStatement
     */
    private function getRepository(): UserRepository
    {
        static $cache;

        if ($cache === null) {
            self::bootKernel();

            /** @psalm-var UserRepository $cache */
            $cache = self::getContainer()->get(UserRepository::class);
        }

        return $cache;
    }
}
