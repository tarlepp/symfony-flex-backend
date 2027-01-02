<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Security/LoginUserCheckerTest.php
 */

namespace App\Tests\Integration\Security;

use App\Entity\User;
use App\Resource\LogLoginFailureResource;
use App\Security\LoginUserChecker;
use App\Security\SecurityUser;
use DateTimeImmutable;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Security\Core\Exception\LockedException;
use Symfony\Component\Security\Core\User\InMemoryUser;
use Throwable;
use function abs;
use function time;

final class LoginUserCheckerTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that user with $failures failures is locked: $locked when maximum is 3')]
    #[TestWith([2, false])]
    #[TestWith([3, true])]
    #[TestWith([4, true])]
    public function testThatUserIsLockedWhenThereAreTooManyFailures(int $failures, bool $locked): void
    {
        $user = new SecurityUser(new User());
        $resource = $this->getMockBuilder(LogLoginFailureResource::class)->disableOriginalConstructor()->getMock();

        $resource
            ->expects($this->once())
            ->method('countSince')
            ->with(
                $user->getUuid(),
                self::callback(
                    static fn (DateTimeImmutable $since): bool => abs(time() - 300 - $since->getTimestamp()) < 10,
                ),
            )
            ->willReturn($failures);

        if ($locked) {
            $this->expectException(LockedException::class);
        }

        new LoginUserChecker($resource, 3, 5)->checkPreAuth($user);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that other users are not checked')]
    public function testThatOtherUsersAreNotChecked(): void
    {
        $user = new InMemoryUser('john', null);
        $resource = $this->getMockBuilder(LogLoginFailureResource::class)->disableOriginalConstructor()->getMock();

        $resource
            ->expects($this->never())
            ->method(self::anything());

        $checker = new LoginUserChecker($resource, 3, 5);
        $checker->checkPreAuth($user);
        $checker->checkPostAuth($user);
    }
}
