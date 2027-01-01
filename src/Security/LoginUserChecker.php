<?php
declare(strict_types = 1);

/**
 * /src/Security/LoginUserChecker.php
 */

namespace App\Security;

use App\Resource\LogLoginFailureResource;
use DateTimeImmutable;
use DateTimeZone;
use Override;
use Symfony\Component\DependencyInjection\Attribute\Autowire;
use Symfony\Component\Security\Core\Authentication\Token\TokenInterface;
use Symfony\Component\Security\Core\Exception\LockedException;
use Symfony\Component\Security\Core\User\UserCheckerInterface;
use Symfony\Component\Security\Core\User\UserInterface;
use Throwable;
use function sprintf;

/**
 * Rejects login of users that have too many recent login failures.
 *
 * This is checked before the password, so response doesn't reveal if the given
 * password was correct or not.
 */
class LoginUserChecker implements UserCheckerInterface
{
    public function __construct(
        private readonly LogLoginFailureResource $logLoginFailureResource,
        #[Autowire('%app.login_lock.max_failures%')]
        private readonly int $maxFailures,
        #[Autowire('%app.login_lock.minutes%')]
        private readonly int $lockMinutes,
    ) {
    }

    /**
     * @throws Throwable
     */
    #[Override]
    public function checkPreAuth(UserInterface $user): void
    {
        if (!$user instanceof SecurityUser) {
            return;
        }

        $since = new DateTimeImmutable(sprintf('-%d minutes', $this->lockMinutes), new DateTimeZone('UTC'));

        if ($this->logLoginFailureResource->countSince($user->getUuid(), $since) >= $this->maxFailures) {
            throw new LockedException('Locked account.');
        }
    }

    #[Override]
    public function checkPostAuth(UserInterface $user, ?TokenInterface $token = null): void
    {
        // Nothing to check after the password has been validated
    }
}
