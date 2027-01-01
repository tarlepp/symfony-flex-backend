<?php
declare(strict_types = 1);

/**
 * /tests/Integration/EventSubscriber/BodySubscriberTest.php
 */

namespace App\Tests\Integration\EventSubscriber;

use App\EventSubscriber\BodySubscriber;
use App\Tests\Utils\StringableArrayObject;
use Generator;
use JsonException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Event\RequestEvent;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Symfony\Component\HttpKernel\HttpKernelInterface;

final class BodySubscriberTest extends KernelTestCase
{
    #[TestDox('Test that `empty` body works like expected')]
    public function testThatEmptyBodyWorksLikeExpected(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request();

        $event = new RequestEvent($kernel, $request, HttpKernelInterface::MAIN_REQUEST);

        new BodySubscriber()
            ->onKernelRequest($event);

        self::assertEmpty($request->query->all());
        self::assertEmpty($request->request->all());
    }

    #[TestDox('Test that `non` JSON content type works like expected')]
    public function testThatNonJsonContentTypeWorksLikeExpected(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $inputQuery = [
            'foo' => 'bar',
        ];

        $inputRequest = [
            'bar' => 'foo',
        ];

        $request = new Request($inputQuery, $inputRequest, [], [], [], [], 'Some content');
        $request->headers->set('Content-Type', 'text/xml');

        $event = new RequestEvent($kernel, $request, HttpKernelInterface::MAIN_REQUEST);

        new BodySubscriber()
            ->onKernelRequest($event);

        self::assertSame($inputQuery, $request->query->all());
        self::assertSame($inputRequest, $request->request->all());
    }

    /**
     * @param StringableArrayObject<string> $expectedParameters
     */
    #[DataProvider('dataProviderTestThatJsonContentReplaceParametersAsExpected')]
    #[TestDox('Test that subscriber converts `$content` content with `$contentType` type to `$expectedParameters`.')]
    public function testThatJsonContentReplaceParametersAsExpected(
        StringableArrayObject $expectedParameters,
        string $contentType,
        string $content,
    ): void {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request(
            [],
            [
                'foobar' => 'foobar',
            ],
            [],
            [],
            [],
            [],
            $content,
        );
        $request->headers->set('Content-Type', $contentType);

        $event = new RequestEvent($kernel, $request, HttpKernelInterface::MAIN_REQUEST);

        $subscriber = new BodySubscriber();
        $subscriber->onKernelRequest($event);

        self::assertSame($expectedParameters->getArrayCopy(), $request->request->all());
    }

    #[TestDox('Test that invalid JSON content throws a `400` HTTP exception')]
    public function testThatInvalidJsonContentThrowsAnException(): void
    {
        self::bootKernel();

        $kernel = self::$kernel;

        self::assertNotNull($kernel);

        $request = new Request([], [], [], [], [], [], '{"Some": "not", "valid" JSON}');

        $event = new RequestEvent($kernel, $request, HttpKernelInterface::MAIN_REQUEST);

        try {
            new BodySubscriber()
                ->onKernelRequest($event);

            self::fail('Expected exception was not thrown');
        } catch (HttpException $exception) {
            self::assertSame(Response::HTTP_BAD_REQUEST, $exception->getStatusCode());
            self::assertSame('Request body is not valid JSON.', $exception->getMessage());
            self::assertInstanceOf(JsonException::class, $exception->getPrevious());
        }
    }

    /**
     * @return Generator<int, array{0: StringableArrayObject<string>, 1: string, 2: string}>
     */
    public static function dataProviderTestThatJsonContentReplaceParametersAsExpected(): Generator
    {
        yield [
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
            '',
            '{"foo": "bar"}',
        ];

        yield [
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
            'application/json',
            '{"foo": "bar"}',
        ];

        yield [
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
            'application/x-json',
            '{"foo": "bar"}',
        ];

        yield [
            new StringableArrayObject([
                'foo' => 'bar',
            ]),
            'text/plain',
            '{"foo": "bar"}',
        ];
    }
}
