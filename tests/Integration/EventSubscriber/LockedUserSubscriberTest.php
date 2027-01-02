<?php
declare(strict_types = 1);

/**
 * /tests/Integration/EventSubscriber/LockedUserSubscriberTest.php
 */

namespace App\Tests\Integration\EventSubscriber;

use App\Entity\LogLoginFailure;
use App\Entity\User as UserEntity;
use App\EventSubscriber\LockedUserSubscriber;
use App\Repository\UserRepository;
use App\Resource\LogLoginFailureResource;
use App\Security\SecurityUser;
use Generator;
use Lexik\Bundle\JWTAuthenticationBundle\Event\AuthenticationSuccessEvent;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Security\Core\Exception\AuthenticationException;
use Symfony\Component\Security\Core\Exception\BadCredentialsException;
use Symfony\Component\Security\Core\Exception\LockedException;
use Symfony\Component\Security\Core\Exception\TooManyLoginAttemptsAuthenticationException;
use Symfony\Component\Security\Core\Exception\UnsupportedUserException;
use Symfony\Component\Security\Core\User\InMemoryUser;
use Symfony\Component\Security\Core\User\UserInterface;
use Symfony\Component\Security\Http\Authenticator\AuthenticatorInterface;
use Symfony\Component\Security\Http\Authenticator\Passport\Badge\UserBadge;
use Symfony\Component\Security\Http\Authenticator\Passport\SelfValidatingPassport;
use Symfony\Component\Security\Http\Event\LoginFailureEvent;
use Throwable;

final class LockedUserSubscriberTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox(
        'Test that `onAuthenticationSuccess` method throws `UnsupportedUserException` when user is not supported',
    )]
    public function testThatOnAuthenticationSuccessThrowsUserNotFoundException(): void
    {
        $this->expectException(UnsupportedUserException::class);
        $this->expectExceptionMessageIsOrContains('Unsupported user.');

        $userRepositoryStub = self::createStub(UserRepository::class);
        $logLoginFailureResourceStub = self::createStub(LogLoginFailureResource::class);

        $event = new AuthenticationSuccessEvent(
            [],
            new InMemoryUser('username', 'password'),
            new Response(),
        );

        new LockedUserSubscriber($userRepositoryStub, $logLoginFailureResourceStub)
            ->onAuthenticationSuccess($event);
    }

    /**
     * @throws Throwable
     */
    #[TestDox(
        'Test that `onAuthenticationSuccess` method calls resource service `reset` method when user is not locked',
    )]
    public function testThatOnAuthenticationSuccessResourceResetMethodIsCalled(): void
    {
        $userRepositoryMock = $this->getMockBuilder(UserRepository::class)->disableOriginalConstructor()->getMock();
        $logLoginFailureResourceMock = $this->getMockBuilder(LogLoginFailureResource::class)
            ->disableOriginalConstructor()
            ->getMock();

        $user = new UserEntity();

        $userRepositoryMock
            ->expects($this->once())
            ->method('loadUserByIdentifier')
            ->with($user->getId())
            ->willReturn($user);

        $logLoginFailureResourceMock
            ->expects($this->once())
            ->method('reset')
            ->with($user);

        $securityUser = new SecurityUser($user);
        $event = new AuthenticationSuccessEvent([], $securityUser, new Response());

        new LockedUserSubscriber($userRepositoryMock, $logLoginFailureResourceMock)
            ->onAuthenticationSuccess($event);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `onLoginFailure` method stores failure of the tried user')]
    public function testThatOnLoginFailureStoresFailure(): void
    {
        $user = new UserEntity();

        $userRepositoryMock = $this->getMockBuilder(UserRepository::class)->disableOriginalConstructor()->getMock();
        $logLoginFailureResourceMock = $this->getMockBuilder(LogLoginFailureResource::class)
            ->disableOriginalConstructor()
            ->getMock();

        $userRepositoryMock
            ->expects($this->once())
            ->method('loadUserByIdentifier')
            ->with($user->getId(), true)
            ->willReturn($user);

        $logLoginFailureResourceMock
            ->expects($this->once())
            ->method('save')
            ->with(self::callback(static fn (LogLoginFailure $entity): bool => $entity->getUser() === $user), true);

        $event = $this->getLoginFailureEvent(new BadCredentialsException(), new SecurityUser($user));

        new LockedUserSubscriber($userRepositoryMock, $logLoginFailureResourceMock)->onLoginFailure($event);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatOnLoginFailureDoesNotStoreFailure')]
    #[TestDox('Test that `onLoginFailure` method does not store failure with $_dataName')]
    public function testThatOnLoginFailureDoesNotStoreFailure(
        AuthenticationException $exception,
        ?UserInterface $user,
        string $firewall,
    ): void {
        $userRepositoryStub = self::createStub(UserRepository::class);
        $userRepositoryStub->method('loadUserByIdentifier')->willReturn(new UserEntity());

        $logLoginFailureResourceMock = $this->getMockBuilder(LogLoginFailureResource::class)
            ->disableOriginalConstructor()
            ->getMock();

        $logLoginFailureResourceMock
            ->expects($this->never())
            ->method(self::anything());

        new LockedUserSubscriber($userRepositoryStub, $logLoginFailureResourceMock)
            ->onLoginFailure($this->getLoginFailureEvent($exception, $user, $firewall));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `onLoginFailure` method does not store failure when user is not found')]
    public function testThatOnLoginFailureDoesNotStoreFailureWhenUserIsNotFound(): void
    {
        $userRepositoryMock = $this->getMockBuilder(UserRepository::class)->disableOriginalConstructor()->getMock();
        $logLoginFailureResourceMock = $this->getMockBuilder(LogLoginFailureResource::class)
            ->disableOriginalConstructor()
            ->getMock();

        $userRepositoryMock
            ->expects($this->once())
            ->method('loadUserByIdentifier')
            ->willReturn(null);

        $logLoginFailureResourceMock
            ->expects($this->never())
            ->method(self::anything());

        $event = $this->getLoginFailureEvent(new BadCredentialsException(), new SecurityUser(new UserEntity()));

        new LockedUserSubscriber($userRepositoryMock, $logLoginFailureResourceMock)->onLoginFailure($event);
    }

    /**
     * @return Generator<string, array{0: AuthenticationException, 1: UserInterface|null, 2: string}>
     */
    public static function dataProviderTestThatOnLoginFailureDoesNotStoreFailure(): Generator
    {
        $user = new SecurityUser(new UserEntity());

        yield 'other firewall' => [new BadCredentialsException(), $user, 'api'];
        yield 'missing passport' => [new BadCredentialsException(), null, 'login'];
        yield 'locked user' => [new LockedException(), $user, 'login'];
        yield 'hidden locked user' => [
            new BadCredentialsException(previous: new LockedException()),
            $user,
            'login',
        ];
        yield 'too many login attempts' => [new TooManyLoginAttemptsAuthenticationException(), $user, 'login'];
        yield 'not supported user' => [new BadCredentialsException(), new InMemoryUser('john', null), 'login'];
    }

    private function getLoginFailureEvent(
        AuthenticationException $exception,
        ?UserInterface $user,
        string $firewall = 'login',
    ): LoginFailureEvent {
        $passport = $user === null
            ? null
            : new SelfValidatingPassport(
                new UserBadge($user->getUserIdentifier(), static fn (): UserInterface => $user),
            );

        return new LoginFailureEvent(
            $exception,
            self::createStub(AuthenticatorInterface::class),
            new Request(),
            null,
            $firewall,
            $passport,
        );
    }
}
