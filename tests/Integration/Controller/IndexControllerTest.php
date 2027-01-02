<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Controller/IndexControllerTest.php
 */

namespace App\Tests\Integration\Controller;

use App\Controller\IndexController;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Response;

final class IndexControllerTest extends KernelTestCase
{
    #[TestDox('Test that `__invoke` method returns proper response')]
    public function testThatInvokeMethodReturnsExpectedResponse(): void
    {
        $response = new IndexController()();
        $content = $response->getContent();

        self::assertSame(Response::HTTP_OK, $response->getStatusCode());
        self::assertNotFalse($content);
        self::assertJson($content);
        self::assertJsonStringEqualsJsonString('{}', $content);
    }
}
