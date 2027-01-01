<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/ProcessCriteriaTest.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods;

use App\Rest\Controller;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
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
    #[TestDox('Test that `processCriteria` receives the matching `Controller::METHOD_*` value from generic methods')]
    public function testThatProcessCriteriaReceivesMethodConstant(): void
    {
        $controller = new ProcessCriteriaTestClass(
            self::createStub(RestResourceInterface::class),
            self::createStub(ResponseHandlerInterface::class),
        );

        $request = Request::create('/');

        $controller->findMethod($request);
        $controller->countMethod($request);
        $controller->idsMethod($request);

        self::assertSame(
            [
                Controller::METHOD_FIND,
                Controller::METHOD_COUNT,
                Controller::METHOD_IDS,
            ],
            $controller->methods,
        );
    }
}
