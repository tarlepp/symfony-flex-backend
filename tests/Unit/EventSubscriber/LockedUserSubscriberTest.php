<?php
declare(strict_types = 1);

/**
 * /tests/Unit/EventSubscriber/LockedUserSubscriberTest.php
 */

namespace App\Tests\Unit\EventSubscriber;

use App\EventSubscriber\LockedUserSubscriber;
use Lexik\Bundle\JWTAuthenticationBundle\Event\AuthenticationSuccessEvent;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Security\Http\Event\LoginFailureEvent;

final class LockedUserSubscriberTest extends KernelTestCase
{
    #[TestDox('Test that `getSubscribedEvents` method returns expected')]
    public function testThatGetSubscribedEventsReturnsExpected(): void
    {
        $expected = [
            AuthenticationSuccessEvent::class => [
                'onAuthenticationSuccess',
                128,
            ],
            'lexik_jwt_authentication.on_authentication_success' => [
                'onAuthenticationSuccess',
                128,
            ],
            LoginFailureEvent::class => 'onLoginFailure',
        ];

        self::assertSame($expected, LockedUserSubscriber::getSubscribedEvents());
    }
}
