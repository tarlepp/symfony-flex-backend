<?php
declare(strict_types = 1);

/**
 * /tests/Integration/EventSubscriber/RequestLogSubscriberTest.php
 */

namespace App\Tests\Integration\EventSubscriber;

use App\Entity\ApiKey;
use App\Entity\User;
use App\EventSubscriber\RequestLogSubscriber;
use App\Security\ApiKeyUser;
use App\Security\SecurityUser;
use App\Security\UserTypeIdentification;
use App\Utils\RequestLogger;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\MockObject\MockObject;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Event\TerminateEvent;
use Throwable;

final class RequestLogSubscriberTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that all expected methods are called from `RequestLogger` class')]
    public function testThatMethodCallsExpectedLoggerMethods(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request(
            [],
            [],
            [],
            [],
            [],
            [
                'REQUEST_URI' => '/foobar',
            ],
        );
        $response = new Response();
        $event = new TerminateEvent($kernel, $request, $response);
        $requestLoggerMock = $this->getRequestLoggerMock();
        $userTypeIdentificationStub = self::createStub(UserTypeIdentification::class);

        $requestLoggerMock
            ->expects($this->once())
            ->method('setRequest')
            ->with($request)
            ->willReturn($requestLoggerMock);

        $requestLoggerMock
            ->expects($this->once())
            ->method('setResponse')
            ->with($event->getResponse())
            ->willReturn($requestLoggerMock);

        $requestLoggerMock
            ->expects($this->once())
            ->method('setMainRequest')
            ->with($event->isMainRequest())
            ->willReturn($requestLoggerMock);

        $requestLoggerMock
            ->expects($this->once())
            ->method('handle');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setUserId');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setApiKeyId');

        new RequestLogSubscriber(
            $requestLoggerMock,
            $userTypeIdentificationStub,
            [],
        )
            ->onTerminateEvent($event);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `RequestLogger::setUserId` method is called')]
    public function testThatSetUserIsCalled(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request(
            [],
            [],
            [],
            [],
            [],
            [
                'REQUEST_URI' => '/foobar',
            ],
        );
        $response = new Response();
        $event = new TerminateEvent($kernel, $request, $response);
        $user = new User();
        $securityUser = new SecurityUser($user);
        $requestLoggerMock = $this->getRequestLoggerMock();
        $userTypeIdentificationMock = $this->getUserTypeIdentificationMock();

        $userTypeIdentificationMock
            ->expects($this->once())
            ->method('getIdentity')
            ->willReturn($securityUser);

        $requestLoggerMock
            ->expects($this->once())
            ->method('setUserId')
            ->with($user->getId())
            ->willReturn($requestLoggerMock);

        $requestLoggerMock
            ->expects($this->never())
            ->method('setApiKeyId');

        new RequestLogSubscriber(
            $requestLoggerMock,
            $userTypeIdentificationMock,
            [],
        )
            ->onTerminateEvent($event);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `RequestLogger::setApiKeyId` method is called')]
    public function testThatSetApiKeyIsCalled(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request(
            [],
            [],
            [],
            [],
            [],
            [
                'REQUEST_URI' => '/foobar',
            ],
        );
        $response = new Response();
        $event = new TerminateEvent($kernel, $request, $response);
        $apiKey = new ApiKey();
        $apiKeyUser = new ApiKeyUser($apiKey, []);
        $requestLoggerMock = $this->getRequestLoggerMock();
        $userTypeIdentificationMock = $this->getUserTypeIdentificationMock();

        $userTypeIdentificationMock
            ->expects($this->once())
            ->method('getIdentity')
            ->willReturn($apiKeyUser);

        $requestLoggerMock
            ->expects($this->once())
            ->method('setApiKeyId')
            ->with($apiKey->getId())
            ->willReturn($requestLoggerMock);

        $requestLoggerMock
            ->expects($this->never())
            ->method('setUserId');

        new RequestLogSubscriber(
            $requestLoggerMock,
            $userTypeIdentificationMock,
            [],
        )
            ->onTerminateEvent($event);
    }

    /**
     * @throws Throwable
     */
    #[TestDox("Test that any methods of `RequestLogger` service aren't called when request method is `OPTIONS`")]
    public function testThatLoggerServiceIsNotCalledIfOptionsRequest(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request([], [], [], [], [], [
            'REQUEST_METHOD' => Request::METHOD_OPTIONS,
            'REQUEST_URI' => '/foobar',
        ]);
        $response = new Response();
        $event = new TerminateEvent($kernel, $request, $response);
        $requestLoggerMock = $this->getRequestLoggerMock();
        $userTypeIdentificationStub = $this->createStub(UserTypeIdentification::class);

        $requestLoggerMock
            ->expects($this->never())
            ->method('setRequest')
            ->with($request)
            ->willReturn($requestLoggerMock);

        new RequestLogSubscriber(
            $requestLoggerMock,
            $userTypeIdentificationStub,
            [],
        )
            ->onTerminateEvent($event);
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatLoggerServiceIsNotCalledWhenUsingSpecifiedIgnoredRoute')]
    #[TestDox(
        'Test that `RequestLogger` service isn\'t used when making request to `$url` with `$ignored` ignored route',
    )]
    public function testThatLoggerServiceIsNotCalledWhenUsingSpecifiedIgnoredRoute(string $url, string $ignored): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request(
            [],
            [],
            [],
            [],
            [],
            [
                'REQUEST_URI' => $url,
            ],
        );
        $response = new Response();
        $event = new TerminateEvent($kernel, $request, $response);
        $requestLoggerMock = $this->getRequestLoggerMock();
        $userTypeIdentificationMock = $this->getUserTypeIdentificationMock();

        $requestLoggerMock
            ->expects($this->never())
            ->method('setRequest');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setResponse');

        $userTypeIdentificationMock
            ->expects($this->never())
            ->method('getIdentity');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setMainRequest');

        $requestLoggerMock
            ->expects($this->never())
            ->method('handle');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setUserId');

        $requestLoggerMock
            ->expects($this->never())
            ->method('setApiKeyId');

        new RequestLogSubscriber(
            $requestLoggerMock,
            $userTypeIdentificationMock,
            [$ignored],
        )
            ->onTerminateEvent($event);
    }

    /**
     * @psalm-return MockObject&RequestLogger
     */
    private function getRequestLoggerMock(): MockObject
    {
        return $this->getMockBuilder(RequestLogger::class)
            ->disableOriginalConstructor()
            ->getMock();
    }

    /**
     * @psalm-return MockObject&UserTypeIdentification
     */
    private function getUserTypeIdentificationMock(): MockObject
    {
        return $this->getMockBuilder(UserTypeIdentification::class)
            ->disableOriginalConstructor()
            ->getMock();
    }

    /**
     * @return Generator<int, array{0: string, 1: string}>
     */
    public static function dataProviderTestThatLoggerServiceIsNotCalledWhenUsingSpecifiedIgnoredRoute(): Generator
    {
        yield ['/', '/'];
        yield ['/healthz', '/healthz'];
        yield ['/version', '/version'];
        yield ['/profiler', '/profiler'];
        yield ['/secret', '/secret/*'];
        yield ['/secret/foo', '/secret/*'];
        yield ['/secret/foo/bar', '/secret/*'];
    }
}
