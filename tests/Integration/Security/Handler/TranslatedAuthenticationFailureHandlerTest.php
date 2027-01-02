<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Security/Handler/TranslatedAuthenticationFailureHandlerTest.php
 */

namespace App\Tests\Integration\Security\Handler;

use App\Security\Handler\TranslatedAuthenticationFailureHandler;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Security\Core\Exception\AuthenticationException;
use Symfony\Component\Security\Core\Exception\TooManyLoginAttemptsAuthenticationException;
use Symfony\Contracts\EventDispatcher\EventDispatcherInterface;
use Symfony\Contracts\Translation\TranslatorInterface;

final class TranslatedAuthenticationFailureHandlerTest extends KernelTestCase
{
    #[TestDox('Test that `onAuthenticationFailure` method calls expected service methods')]
    public function testThatOnAuthenticationFailureMethodCallsExpectedServiceMethods(): void
    {
        $dispatcher = $this->getMockBuilder(EventDispatcherInterface::class)->getMock();
        $translator = $this->getMockBuilder(TranslatorInterface::class)->getMock();

        $translator
            ->expects($this->once())
            ->method('trans')
            ->with(
                'Invalid credentials.',
                [],
                'security',
            )
            ->willReturn('Invalid credentials.');

        $dispatcher
            ->expects($this->once())
            ->method('dispatch');

        $request = new Request();
        $exception = new AuthenticationException('Invalid credentials.');

        new TranslatedAuthenticationFailureHandler($dispatcher, $translator)
            ->onAuthenticationFailure($request, $exception);
    }

    #[DataProvider('dataProviderTestThatTooManyLoginAttemptsReturnsExpectedResponse')]
    #[TestDox('Test that too many login attempts with `$threshold` minutes returns `Retry-After: $retryAfter` header')]
    public function testThatTooManyLoginAttemptsReturnsExpectedResponse(
        ?int $threshold,
        string $retryAfter,
        string $message,
    ): void {
        $dispatcher = $this->getMockBuilder(EventDispatcherInterface::class)->getMock();

        $dispatcher
            ->expects($this->once())
            ->method('dispatch');

        $translator = self::getContainer()->get(TranslatorInterface::class);

        $response = new TranslatedAuthenticationFailureHandler($dispatcher, $translator)
            ->onAuthenticationFailure(new Request(), new TooManyLoginAttemptsAuthenticationException($threshold));

        self::assertSame(Response::HTTP_TOO_MANY_REQUESTS, $response->getStatusCode());
        self::assertSame($retryAfter, $response->headers->get('Retry-After'));
        self::assertJsonStringEqualsJsonString(
            '{"code":429,"message":"' . $message . '"}',
            (string)$response->getContent(),
        );
    }

    /**
     * @return Generator<string, array{0: int|null, 1: string, 2: string}>
     */
    public static function dataProviderTestThatTooManyLoginAttemptsReturnsExpectedResponse(): Generator
    {
        yield 'unknown' => [null, '60', 'Too many failed login attempts, please try again later.'];
        yield 'zero' => [0, '60', 'Too many failed login attempts, please try again later.'];
        yield 'one' => [1, '60', 'Too many failed login attempts, please try again in 1 minute.'];
        yield 'many' => [3, '180', 'Too many failed login attempts, please try again in 3 minutes.'];
    }
}
