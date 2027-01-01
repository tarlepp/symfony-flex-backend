<?php
declare(strict_types = 1);

/**
 * /tests/Functional/Repository/LogLoginFailureRepositoryTest.php
 */

namespace App\Tests\Functional\Repository;

use App\Entity\LogLoginFailure;
use App\Repository\LogLoginFailureRepository;
use App\Repository\UserRepository;
use DateTimeImmutable;
use DateTimeZone;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;

final class LogLoginFailureRepositoryTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `clear` method works as expected')]
    public function testThatClearMethodWorksAssExpected(): void
    {
        self::bootKernel();

        /** @psalm-var UserRepository $userRepository */
        $userRepository = self::getContainer()->get(UserRepository::class);

        /** @psalm-var LogLoginFailureRepository $logLoginFailureRepository */
        $logLoginFailureRepository = self::getContainer()->get(LogLoginFailureRepository::class);

        $user = $userRepository->find('20000000-0000-1000-8000-000000000001');

        self::assertNotNull($user);

        $entity = new LogLoginFailure($user);

        $logLoginFailureRepository->save($entity);

        self::assertCount(1, $logLoginFailureRepository->findAll());
        self::assertSame(1, $logLoginFailureRepository->clear($user));

        /** @var array<int, LogLoginFailure> $afterClear */
        $afterClear = $logLoginFailureRepository->findAll();

        self::assertEmpty($afterClear);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `countSince` method counts only recent failures of the given user')]
    public function testThatCountSinceMethodWorksAsExpected(): void
    {
        self::bootKernel();

        $userRepository = self::getContainer()->get(UserRepository::class);
        $repository = self::getContainer()->get(LogLoginFailureRepository::class);

        $user = $userRepository->find('20000000-0000-1000-8000-000000000001');
        $otherUser = $userRepository->find('20000000-0000-1000-8000-000000000002');

        self::assertNotNull($user);
        self::assertNotNull($otherUser);

        $repository->save(new LogLoginFailure($user));
        $repository->save(new LogLoginFailure($user));
        $repository->save(new LogLoginFailure($otherUser));

        $timezone = new DateTimeZone('UTC');

        try {
            self::assertSame(
                2,
                $repository->countSince($user->getId(), new DateTimeImmutable('-1 minute', $timezone)),
            );
            self::assertSame(
                0,
                $repository->countSince($user->getId(), new DateTimeImmutable('+1 minute', $timezone)),
            );
        } finally {
            $repository->clear($user);
            $repository->clear($otherUser);
        }
    }
}
