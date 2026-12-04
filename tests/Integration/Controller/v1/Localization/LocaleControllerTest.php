<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Controller/v1/Localization/LocaleControllerTest.php
 */

namespace App\Tests\Integration\Controller\v1\Localization;

use App\Controller\v1\Localization\LocaleController;
use App\Service\Localization;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Response;

final class LocaleControllerTest extends KernelTestCase
{
    #[TestDox('Test that controller calls expected service method(s) and returns expected response')]
    public function testThatInvokeMethodCallsExpectedServiceMethods(): void
    {
        $Localization = $this->getMockBuilder(Localization::class)->disableOriginalConstructor()->getMock();

        $Localization
            ->expects(static::once())
            ->method('getLocales')
            ->willReturn(['fi', 'en']);

        $response = new LocaleController($Localization)();
        $content = $response->getContent();

        self::assertSame(Response::HTTP_OK, $response->getStatusCode());
        self::assertNotFalse($content);
        self::assertJson('["fi", "en"]', $content);
    }
}
