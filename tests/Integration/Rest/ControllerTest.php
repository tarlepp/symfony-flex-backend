<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/ControllerTest.php
 */

namespace App\Tests\Integration\Rest;

use App\Controller\v1\ApiKey\ApiKeyController;
use App\DTO\ApiKey\ApiKey;
use App\DTO\RestDtoInterface;
use App\Resource\ApiKeyResource;
use App\Rest\Controller;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\ResponseHandler;
use App\Tests\Utils\PhpUnitUtil;
use PHPUnit\Framework\Attributes\TestDox;
use stdClass;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Serializer\Serializer;
use Throwable;
use UnexpectedValueException;

final class ControllerTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox("Test that `getResource` method doesn't throw an exception if `Resource` service is set")]
    public function testThatGetResourceDoesNotThrowsAnExceptionIfSet(): void
    {
        $resourceStub = self::createStub(ApiKeyResource::class);

        $controller = new ApiKeyController($resourceStub);
        $controller->setResponseHandler(new ResponseHandler(new Serializer()));

        self::assertSame($resourceStub, $controller->getResource());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getResponseHandler` method throws an exception if `ResponseHandler` service is not set')]
    public function testThatGetResponseHandlerThrowsAnExceptionIfNotSet(): void
    {
        $this->expectException(UnexpectedValueException::class);
        $this->expectExceptionMessageIsOrContains('ResponseHandler service not set');

        $class = new class(self::createStub(RestResourceInterface::class)) extends Controller {
        };

        $class->getResponseHandler();
    }

    /**
     * @throws Throwable
     */
    #[TestDox("Test that `getResponseHandler` method doesn't throw an exception if `ResponseHandler` service is set")]
    public function testThatGetResponseHandlerDoesNotThrowsAnExceptionIfSet(): void
    {
        $resourceStub = self::createStub(ApiKeyResource::class);

        $controller = new ApiKeyController($resourceStub);
        $controller->setResponseHandler(new ResponseHandler(new Serializer()));

        self::assertInstanceOf(ResponseHandler::class, $controller->getResponseHandler());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getDtoClass` method calls expected `Resource` service method')]
    public function testThatGetDtoClassCallsExpectedServiceMethods(): void
    {
        $dtoClassStub = self::createStub(RestDtoInterface::class);
        $resourceMock = $this->getMockBuilder(ApiKeyResource::class)->disableOriginalConstructor()->getMock();

        $controller = new ApiKeyController($resourceMock);
        $controller->setResponseHandler(new ResponseHandler(new Serializer()));

        $resourceMock
            ->expects($this->once())
            ->method('getDtoClass')
            ->willReturn($dtoClassStub::class);

        $controller->getDtoClass();
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getDtoClass` method throws an exception when `Resource` class not returning expected')]
    public function testThatGetDtoClassThrowsAnExceptionIfResourceDoesNotReturnExpectedClass(): void
    {
        $resourceMock = $this->getMockBuilder(ApiKeyResource::class)->disableOriginalConstructor()->getMock();

        $controller = new ApiKeyController($resourceMock);
        $controller->setResponseHandler(new ResponseHandler(new Serializer()));

        $this->expectException(UnexpectedValueException::class);
        $this->expectExceptionMessageIsOrContains(
            'Given DTO class \'stdClass\' is not implementing \'App\DTO\RestDtoInterface\' interface.',
        );

        $resourceMock
            ->expects($this->once())
            ->method('getDtoClass')
            ->willReturn(stdClass::class);

        $controller->getDtoClass();
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getDtoClass` returns expected when using custom DTO class mapping')]
    public function testThatGetDtoClassWorksAsExpectedWithGivenDtoClasses(): void
    {
        $resourceStub = self::createStub(ApiKeyResource::class);

        $controller = new ApiKeyController($resourceStub);
        $controller->setResponseHandler(new ResponseHandler(new Serializer()));

        $dtoClasses = [
            'foo' => ApiKey::class,
        ];

        /** @var array<string, string> $originalDtoClasses */
        $originalDtoClasses = PhpUnitUtil::getProperty('dtoClasses', $controller);

        PhpUnitUtil::setProperty('dtoClasses', $dtoClasses, $controller);

        try {
            self::assertSame(ApiKey::class, $controller->getDtoClass('foo'));
        } finally {
            // Property is static, so without this the change would affect other tests
            PhpUnitUtil::setProperty('dtoClasses', $originalDtoClasses, $controller);
        }
    }
}
