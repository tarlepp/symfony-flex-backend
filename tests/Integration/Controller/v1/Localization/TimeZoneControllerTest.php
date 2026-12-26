<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Controller/v1/Localization/TimeZoneControllerTest.php
 */

namespace App\Tests\Integration\Controller\v1\Localization;

use App\Controller\v1\Localization\TimeZoneController;
use App\Service\Localization;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Response;

final class TimeZoneControllerTest extends KernelTestCase
{
    #[TestDox('Test that controller calls expected service method(s) and returns expected response')]
    public function testThatInvokeMethodCallsExpectedServiceMethods(): void
    {
        $Localization = $this->getMockBuilder(Localization::class)->disableOriginalConstructor()->getMock();

        $Localization
            ->expects(static::once())
            ->method('getTimeZones')
            ->willReturn([
                [
                    'timezone' => 'Europe',
                    'identifier' => 'Europe/Helsinki',
                    'offset' => 'GMT+2:00',
                    'value' => 'Europe/Helsinki',
                ],
            ]);

        $response = new TimeZoneController($Localization)();
        $content = $response->getContent();

        self::assertSame(Response::HTTP_OK, $response->getStatusCode());
        self::assertNotFalse($content);
        self::assertJson(
            '[{"timezone":"Europe","identifier":"Europe/Helsinki","offset":"GMT+2:00","value":"Europe/Helsinki"}]',
            $content,
        );
    }
}
