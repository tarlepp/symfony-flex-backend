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
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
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
    private function callGenericMethods(): ProcessCriteriaTestClass
    {
        $controller = new ProcessCriteriaTestClass(
            self::createStub(RestResourceInterface::class),
            self::createStub(ResponseHandlerInterface::class),
        );

        $request = Request::create('/');

        $controller->findMethod($request);
        $controller->countMethod($request);
        $controller->idsMethod($request);

        return $controller;
    }
}
