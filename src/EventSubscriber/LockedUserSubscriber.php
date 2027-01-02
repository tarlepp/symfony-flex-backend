<?php
declare(strict_types = 1);

/**
 * /src/EventSubscriber/LockedUserSubscriber.php
 */

namespace App\EventSubscriber;

use App\Entity\LogLoginFailure;
use App\Entity\User;
use App\Repository\UserRepository;
use App\Resource\LogLoginFailureResource;
use App\Security\LoginUserChecker;
use App\Security\SecurityUser;
use Lexik\Bundle\JWTAuthenticationBundle\Event\AuthenticationSuccessEvent;
use Lexik\Bundle\JWTAuthenticationBundle\Events;
use Override;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\Security\Core\Exception\BadCredentialsException;
use Symfony\Component\Security\Core\Exception\UnsupportedUserException;
use Symfony\Component\Security\Core\User\UserInterface;
use Symfony\Component\Security\Http\Event\LoginFailureEvent;
use Throwable;

/**
 * Keeps track of login failures, that are used to lock the user.
 *
 * @see LoginUserChecker
 */
class LockedUserSubscriber implements EventSubscriberInterface
{
    private const string LOGIN_FIREWALL = 'login';

    public function __construct(
        private readonly UserRepository $userRepository,
        private readonly LogLoginFailureResource $logLoginFailureResource,
    ) {
    }

    /**
     * {@inheritDoc}
     */
    #[Override]
    public static function getSubscribedEvents(): array
    {
        return [
            AuthenticationSuccessEvent::class => [
                'onAuthenticationSuccess',
                128,
            ],
            Events::AUTHENTICATION_SUCCESS => [
                'onAuthenticationSuccess',
                128,
            ],
            LoginFailureEvent::class => 'onLoginFailure',
        ];
    }

    /**
     * @throws Throwable
     */
    public function onAuthenticationSuccess(AuthenticationSuccessEvent $event): void
    {
        $user = $this->getUser($event->getUser()) ?? throw new UnsupportedUserException('Unsupported user.');

        $this->logLoginFailureResource->reset($user);
    }

    /**
     * @throws Throwable
     */
    public function onLoginFailure(LoginFailureEvent $event): void
    {
        $exception = $event->getException();
        $passport = $event->getPassport();

        // Symfony hides unknown and locked users behind this same exception, with the original one as previous. Those
        // must not be stored, otherwise login attempts would extend the lock.
        if (
            $event->getFirewallName() !== self::LOGIN_FIREWALL
            || $passport === null
            || !$exception instanceof BadCredentialsException
            || $exception->getPrevious() !== null
        ) {
            return;
        }

        $user = $this->getUser($passport->getUser());

        if ($user !== null) {
            $this->logLoginFailureResource->save(new LogLoginFailure($user), true);
        }
    }

    /**
     * @throws Throwable
     */
    private function getUser(UserInterface $user): ?User
    {
        return $user instanceof SecurityUser
            ? $this->userRepository->loadUserByIdentifier($user->getUserIdentifier(), true)
            : null;
    }
}
