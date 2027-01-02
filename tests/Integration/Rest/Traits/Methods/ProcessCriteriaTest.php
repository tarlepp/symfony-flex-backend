<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/ProcessCriteriaTest.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods;

use App\Rest\Controller;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Methods\CountMethod;
use App\Rest\Traits\Methods\FindMethod;
use App\Rest\Traits\Methods\IdsMethod;
use App\Tests\Integration\Rest\Traits\Methods\src\ProcessCriteriaTestClass;
use App\Tests\Utils\PhpUnitUtil;
use Closure;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Throwable;

final class ProcessCriteriaTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `processCriteria` receives the full name of the generic method that is running')]
    public function testThatProcessCriteriaReceivesFullMethodName(): void
    {
        self::assertSame(
            [
                // List also counts all the matching items
                CountMethod::class . '::countMethod',
                FindMethod::class . '::findMethod',
                CountMethod::class . '::countMethod',
                IdsMethod::class . '::idsMethod',
            ],
            $this->callGenericMethods()->methods,
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `isRestMethod` matches only the `Controller::METHOD_*` value of the running method')]
    public function testThatIsRestMethodMatchesOnlyRunningMethod(): void
    {
        self::assertSame(
            [
                // List also counts all the matching items
                [Controller::METHOD_COUNT],
                [Controller::METHOD_FIND],
                [Controller::METHOD_COUNT],
                [Controller::METHOD_IDS],
            ],
            $this->callGenericMethods()->matches,
        );
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatIsRestMethodDoesNotMatch')]
    #[TestDox('Test that `isRestMethod` does not match method `$method` with `$restMethod`')]
    public function testThatIsRestMethodDoesNotMatch(string $method, string $restMethod): void
    {
        self::assertFalse(PhpUnitUtil::callMethod($this->getController(), 'isRestMethod', [$method, $restMethod]));
    }

    /**
     * @param Closure(ProcessCriteriaTestClass, Request): Response $callMethod
     */
    #[DataProvider('dataProviderGenericMethods')]
    #[TestDox('Test that `processCriteria` is not called by `$_dataName` when the HTTP method is not allowed')]
    public function testThatProcessCriteriaIsNotCalledWithWrongHttpMethod(Closure $callMethod): void
    {
        $this->assertThatProcessCriteriaIsNotCalled(
            $callMethod,
            Request::create('/', Request::METHOD_POST),
            Response::HTTP_METHOD_NOT_ALLOWED,
        );
    }

    /**
     * @param Closure(ProcessCriteriaTestClass, Request): Response $callMethod
     */
    #[DataProvider('dataProviderGenericMethods')]
    #[TestDox('Test that `processCriteria` is not called by `$_dataName` when `?where` parameter is not valid JSON')]
    public function testThatProcessCriteriaIsNotCalledWithInvalidWhereParameter(Closure $callMethod): void
    {
        $this->assertThatProcessCriteriaIsNotCalled(
            $callMethod,
            Request::create('/?where=foo'),
            Response::HTTP_BAD_REQUEST,
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `processCriteria` is not called when fetching a single entity with `findOneMethod`')]
    public function testThatProcessCriteriaIsNotCalledWithFindOneMethod(): void
    {
        $controller = $this->getController();

        $controller->findOneMethod(Request::create('/'), 'some-id');

        self::assertSame([], $controller->methods);
    }

    /**
     * @throws Throwable
     */
    private function callGenericMethods(): ProcessCriteriaTestClass
    {
        $controller = $this->getController();
        $request = Request::create('/');

        $controller->findMethod($request);
        $controller->countMethod($request);
        $controller->idsMethod($request);

        return $controller;
    }

    private function getController(): ProcessCriteriaTestClass
    {
        $responseHandlerStub = self::createStub(ResponseHandlerInterface::class);

        $responseHandlerStub
            ->method('createResponse')
            ->willReturnCallback(static fn (): Response => new Response());

        return new ProcessCriteriaTestClass(
            self::createStub(RestResourceInterface::class),
            $responseHandlerStub,
        );
    }

    /**
     * @param Closure(ProcessCriteriaTestClass, Request): Response $callMethod
     */
    private function assertThatProcessCriteriaIsNotCalled(Closure $callMethod, Request $request, int $statusCode): void
    {
        $controller = $this->getController();
        $exception = null;

        try {
            $callMethod($controller, $request);
        } catch (HttpException $exception) {
        }

        self::assertInstanceOf(HttpException::class, $exception);
        self::assertSame($statusCode, $exception->getStatusCode());
        self::assertSame([], $controller->methods);
    }

    /**
     * @return Generator<string, array{0: string, 1: string}, null, void>
     */
    public static function dataProviderTestThatIsRestMethodDoesNotMatch(): Generator
    {
        $method = FindMethod::class . '::findMethod';

        yield 'another generic method' => [$method, Controller::METHOD_COUNT];
        yield 'method name that starts with the same text' => [$method, Controller::METHOD_FIND_ONE];
        yield 'action name' => [$method, Controller::ACTION_FIND];
        yield 'end of the method name' => [$method, 'Method'];
        yield 'different letter case' => [$method, 'FINDMETHOD'];
        yield 'empty method name' => [$method, ''];
        yield 'full method name' => [$method, $method];
        yield 'running method name that only ends with the same text' => [
            FindMethod::class . '::customfindMethod',
            Controller::METHOD_FIND,
        ];
        yield 'running method without class name' => [Controller::METHOD_FIND, Controller::METHOD_FIND];
        yield 'empty running method' => ['', Controller::METHOD_FIND];
    }

    /**
     * Shared by:
     *  - testThatProcessCriteriaIsNotCalledWithWrongHttpMethod
     *  - testThatProcessCriteriaIsNotCalledWithInvalidWhereParameter
     *
     * @return Generator<string, array{0: Closure(ProcessCriteriaTestClass, Request): Response}, null, void>
     */
    public static function dataProviderGenericMethods(): Generator
    {
        yield Controller::METHOD_FIND => [
            static fn (ProcessCriteriaTestClass $controller, Request $request): Response => $controller
                ->findMethod($request),
        ];

        yield Controller::METHOD_COUNT => [
            static fn (ProcessCriteriaTestClass $controller, Request $request): Response => $controller
                ->countMethod($request),
        ];

        yield Controller::METHOD_IDS => [
            static fn (ProcessCriteriaTestClass $controller, Request $request): Response => $controller
                ->idsMethod($request),
        ];
    }
}
