<?php
declare(strict_types = 1);

namespace App\Tests\Integration\Rest\Traits\Methods;

use App\DTO\RestDtoInterface;
use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Tests\Integration\Rest\Traits\Methods\src\UpdateAndPatchMethodTestClass;
use Exception;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\TestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Symfony\Component\HttpKernel\Exception\MethodNotAllowedHttpException;
use Throwable;

final class UpdateAndPatchMethodTest extends TestCase
{
    /**
     * @param 'update'|'patch' $operation
     *
     * @throws Throwable
     */
    #[DataProvider('operations')]
    #[TestDox('Test that `$operation` uses its resource operation and response for a custom allowed POST request')]
    public function testCustomAllowedMethodsPreserveTheSelectedOperation(string $operation): void
    {
        $request = Request::create('/resource/id', Request::METHOD_POST);
        $dto = self::createStub(RestDtoInterface::class);
        $entity = self::createStub(EntityInterface::class);
        $response = new Response();
        $resource = $this->createMock(RestResourceInterface::class);
        $resource->expects($this->once())
            ->method($operation)
            ->with('id', $dto, true)
            ->willReturn($entity);
        $handler = $this->createMock(ResponseHandlerInterface::class);
        $handler->expects($this->once())
            ->method('createResponse')
            ->with($request, $entity, $resource)
            ->willReturn($response);
        $controller = new UpdateAndPatchMethodTestClass($resource, $handler);

        $actual = match ($operation) {
            'update' => $controller->updateMethod($request, $dto, 'id', [Request::METHOD_POST]),
            'patch' => $controller->patchMethod($request, $dto, 'id', [Request::METHOD_POST]),
        };

        self::assertSame($response, $actual);
    }

    /**
     * @param 'update'|'patch' $operation
     *
     * @throws Throwable
     */
    #[DataProvider('operations')]
    #[TestDox('Test that `$operation` rejects GET when only POST is allowed')]
    public function testCustomAllowedMethodsRejectOtherRequests(string $operation): void
    {
        $controller = new UpdateAndPatchMethodTestClass(
            self::createStub(RestResourceInterface::class),
            self::createStub(ResponseHandlerInterface::class),
        );
        $request = Request::create('/resource/id', Request::METHOD_GET);
        $dto = self::createStub(RestDtoInterface::class);

        $this->expectException(MethodNotAllowedHttpException::class);

        match ($operation) {
            'update' => $controller->updateMethod($request, $dto, 'id', [Request::METHOD_POST]),
            'patch' => $controller->patchMethod($request, $dto, 'id', [Request::METHOD_POST]),
        };
    }

    /**
     * @param 'update'|'patch' $operation
     *
     * @throws Throwable
     */
    #[DataProvider('operations')]
    #[TestDox('Test that `$operation` translates response handler failures to HTTP 400 and preserves the cause')]
    public function testResponseHandlerFailuresAreTranslated(string $operation): void
    {
        $resource = $this->createStub(RestResourceInterface::class);
        $handler = $this->createStub(ResponseHandlerInterface::class);
        $failure = new Exception('response failure');
        $handler->method('createResponse')->willThrowException($failure);
        $controller = new UpdateAndPatchMethodTestClass($resource, $handler);
        $dto = self::createStub(RestDtoInterface::class);
        $request = Request::create(
            '/resource/id',
            $operation === 'update' ? Request::METHOD_PUT : Request::METHOD_PATCH,
        );

        try {
            match ($operation) {
                'update' => $controller->updateMethod($request, $dto, 'id'),
                'patch' => $controller->patchMethod($request, $dto, 'id'),
            };
            self::fail('Expected the response handler failure to be translated.');
        } catch (HttpException $exception) {
            self::assertSame(Response::HTTP_BAD_REQUEST, $exception->getStatusCode());
            self::assertSame($failure, $exception->getPrevious());
        }
    }

    /**
     * @return iterable<string, array{'update'|'patch'}>
     */
    public static function operations(): iterable
    {
        yield 'PUT' => ['update'];
        yield 'PATCH' => ['patch'];
    }
}
