<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/ControllerCollectionTest.php
 */

namespace App\Tests\Integration\Rest;

use App\Controller\v1\ApiKey\ApiKeyController;
use App\Controller\v1\Auth\GetTokenController;
use App\Controller\v1\Role\FindOneRoleController;
use App\Controller\v1\Role\RoleController;
use App\Controller\v1\User\DeleteUserController;
use App\Controller\v1\User\UserController;
use App\Controller\v1\UserGroup\UserGroupController;
use App\Rest\Controller;
use App\Rest\ControllerCollection;
use App\Rest\Interfaces\ControllerInterface;
use ArrayObject;
use Generator;
use InvalidArgumentException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Psr\Log\LoggerInterface;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;

final class ControllerCollectionTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that `get` method throws an exception when specified `REST` controller is not found')]
    public function testThatGetMethodThrowsAnException(): void
    {
        $loggerStub = self::createStub(LoggerInterface::class);

        $this->expectException(InvalidArgumentException::class);
        $this->expectExceptionMessageIsOrContains('REST controller \'FooBar\' does not exist');

        /** @var ArrayObject<int, ControllerInterface> $iteratorAggregate */
        $iteratorAggregate = new ArrayObject();

        new ControllerCollection($iteratorAggregate, $loggerStub)
            ->get('FooBar');
    }

    #[TestDox('Test that `getAll` method returns expected count of `REST` controllers')]
    public function testThatGetAllReturnsCorrectCountOfRestControllers(): void
    {
        $collection = $this->getCollection();

        self::assertCount(13, $collection->getAll());
    }

    /**
     * @param class-string<Controller> $controllerName
     */
    #[DataProvider('dataProviderTestThatGetReturnsExpectedController')]
    #[TestDox('Test that `get` method with `$controllerName` input returns instance of that controller')]
    public function testThatGetReturnsExpectedController(string $controllerName): void
    {
        $collection = $this->getCollection();

        self::assertInstanceOf($controllerName, $collection->get($controllerName));
    }

    /**
     * @param class-string<Controller>|string|null $controller
     */
    #[DataProvider('dataProviderTestThatHasReturnsExpected')]
    #[TestDox('Test that `has` method returns `$expected` with `$controller` input')]
    public function testThatHasReturnsExpected(bool $expected, ?string $controller): void
    {
        $collection = $this->getCollection();

        self::assertSame($expected, $collection->has($controller));
    }

    /**
     * @return ControllerCollection<ControllerInterface>
     */
    private function getCollection(): ControllerCollection
    {
        self::bootKernel();

        return self::getContainer()->get(ControllerCollection::class);
    }

    /**
     * @return Generator<int, array{0: class-string<Controller>}>
     */
    public static function dataProviderTestThatGetReturnsExpectedController(): Generator
    {
        yield [ApiKeyController::class];
        yield [RoleController::class];
        yield [FindOneRoleController::class];
        yield [UserController::class];
        yield [UserGroupController::class];
        yield [DeleteUserController::class];
    }

    /**
     * @return Generator<int, array{0: bool, 1: class-string<Controller>|string|null}>
     */
    public static function dataProviderTestThatHasReturnsExpected(): Generator
    {
        yield [true, ApiKeyController::class];
        yield [true, RoleController::class];
        yield [true, FindOneRoleController::class];
        yield [true, UserController::class];
        yield [true, UserGroupController::class];
        yield [true, DeleteUserController::class];
        yield [false, null];
        yield [false, 'foobar'];
        yield [false, GetTokenController::class];
    }
}
