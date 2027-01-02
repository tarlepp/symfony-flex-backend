<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Resource/GenericResourceTest.php
 */

namespace App\Tests\Integration\Resource;

use App\DTO\User\User as UserDto;
use App\Entity\User as UserEntity;
use App\Repository\UserRepository;
use App\Resource\UserResource;
use App\Security\RolesService;
use App\Tests\Integration\Rest\Traits\EntityRestResource;
use App\Tests\Utils\StringableArrayObject;
use Doctrine\Bundle\DoctrineBundle\Registry;
use Doctrine\ORM\Mapping\ClassMetadata;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\MockObject\MockObject;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Symfony\Component\Security\Core\Role\RoleHierarchyInterface;
use Symfony\Component\Validator\ConstraintViolationListInterface;
use Symfony\Component\Validator\Exception\ValidatorException;
use Symfony\Component\Validator\Validator\ValidatorInterface;
use Throwable;
use UnexpectedValueException;
use function array_values;

final class GenericResourceTest extends KernelTestCase
{
    #[TestDox('Test without DTO class `getDtoClass` method call throws an exception')]
    public function testThatGetDtoClassThrowsAnExceptionWithoutDto(): void
    {
        $resource = $this->getResource(self::createStub(UserRepository::class));

        $this->expectException(UnexpectedValueException::class);
        $this->expectExceptionMessageMatches('/DTO class not specified for \'.*\' resource/');

        $resource->setDtoClass('')
            ->getDtoClass();
    }

    #[TestDox('Test that `getDtoClass` returns expected value when custom DTO is set')]
    public function testThatGetDtoClassReturnsExpectedDto(): void
    {
        $resource = $this->getResource(self::createStub(UserRepository::class));

        $resource->setDtoClass('foobar');

        self::assertSame('foobar', $resource->getDtoClass());
    }

    #[TestDox('Test that resources share the same limits by default')]
    public function testThatResourceHasDefaultLimits(): void
    {
        $resource = $this->getResource(self::createStub(UserRepository::class));

        self::assertSame(1000, $resource->getDefaultLimit());
        self::assertSame(1000, $resource->getMaxLimit());
    }

    #[TestDox('Test that resource can define its own limits')]
    public function testThatResourceCanDefineItsOwnLimits(): void
    {
        $resource = new class(self::createStub(UserRepository::class)) extends EntityRestResource {
            #[Override]
            protected int $defaultLimit = 25;

            #[Override]
            protected int $maxLimit = 50;
        };

        self::assertSame(25, $resource->getDefaultLimit());
        self::assertSame(50, $resource->getMaxLimit());
    }

    #[TestDox('Test that default limit is never over the maximum limit')]
    public function testThatDefaultLimitIsNotOverMaximumLimit(): void
    {
        $resource = new class(self::createStub(UserRepository::class)) extends EntityRestResource {
            #[Override]
            protected int $maxLimit = 50;
        };

        self::assertSame(50, $resource->getDefaultLimit());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `getEntityName` method calls expected repository methods and returns expected value')]
    public function testThatGetEntityNameCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('getEntityName')
            ->willReturn('someEntity');

        self::assertSame('someEntity', $resource->getEntityName());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `getReference` method calls expected repository methods and returns expected value')]
    public function testThatGetReferenceCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('getReference')
            ->with($entity->getId())
            ->willReturn($entity);

        self::assertSame($entity, $resource->getReference($entity->getId()));
    }

    /**
     * @throws Throwable
     */
    #[TestDox(
        'Test that calling `getAssociations` method calls expected repository methods and returns expected value',
    )]
    public function testThatGetAssociationsCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('getAssociations')
            ->willReturn([
                'entity1' => 'foo',
                'entity2' => 'bar',
            ]);

        self::assertSame(['entity1', 'entity2'], $resource->getAssociations());
    }

    /**
     * @throws Throwable
     */
    #[TestDox(
        'Test that calling `getDtoForEntity` method calls expected repository methods and returns expected value',
    )]
    public function testThatGetDtoForEntityCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('find')
            ->with($entity->getId())
            ->willReturn($entity);

        $newDto = $resource->getDtoForEntity($entity->getId(), UserDto::class, new UserDto());

        self::assertInstanceOf(UserDto::class, $newDto);
        self::assertSame($entity->getId(), $newDto->getId());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `getDtoForEntity` method throws an exception if entity is not found')]
    public function testThatGetDtoForEntityThrowsAnExceptionIfEntityWasNotFound(): void
    {
        $this->expectException(NotFoundHttpException::class);
        $this->expectExceptionMessageIsOrContains('Not found');

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('find')
            ->with('some id')
            ->willReturn(null);

        $resource->getDtoForEntity('some id', UserDto::class, new UserDto());
    }

    /**
     * @param StringableArrayObject<covariant mixed> $expectedArguments
     * @param StringableArrayObject<covariant mixed> $arguments
     * @psalm-suppress MixedArgument
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatFindCallsExpectedRepositoryMethodWithCorrectParameters')]
    #[TestDox(
        'Test that `findByAdvanced` method is called with `$expectedArguments` when using `$arguments` arguments',
    )]
    public function testThatFindCallsExpectedRepositoryMethodWithCorrectParameters(
        StringableArrayObject $expectedArguments,
        StringableArrayObject $arguments,
    ): void {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $results = [
            new UserEntity(),
            new UserEntity(),
            new UserEntity(),
        ];

        $repositoryMock
            ->expects($this->once())
            ->method('findByAdvanced')
            ->with(...array_values($expectedArguments->getArrayCopy()))
            ->willReturn($results);

        self::assertSame($results, $resource->find(...$arguments->getArrayCopy()));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `findOne` method calls expected repository methods and returns expected value')]
    public function testThatFindOneCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('findAdvanced')
            ->with($entity->getId())
            ->willReturn($entity);

        self::assertSame($entity, $resource->findOne($entity->getId()));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `findOne` method returns null if entity is not found and exception bit is not set')]
    public function testThatFindOneReturnsNullIfEntityIsNotFound(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('findAdvanced')
            ->with('some id')
            ->willReturn(null);

        self::assertNull($resource->findOne('some id'));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `findOne` method throws an exception if entity is not found and exception bit is set')]
    public function testThatFindOneThrowsAnExceptionIfEntityWasNotFound(): void
    {
        $this->expectException(NotFoundHttpException::class);
        $this->expectExceptionMessageIsOrContains('Not found');

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('findAdvanced')
            ->with('some id')
            ->willReturn(null);

        $resource->findOne('some id', true);
    }

    /**
     * @param StringableArrayObject<covariant mixed> $expectedArguments
     * @param StringableArrayObject<covariant mixed> $arguments
     * @psalm-suppress MixedArgument
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatFindOneByCallsExpectedRepositoryMethodWithCorrectParameters')]
    #[TestDox('Test that `findOneBy` method is called with `$expectedArguments` when using `$arguments` arguments')]
    public function testThatFindOneByCallsExpectedRepositoryMethodWithCorrectParameters(
        StringableArrayObject $expectedArguments,
        StringableArrayObject $arguments,
    ): void {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with(...array_values($expectedArguments->getArrayCopy()))
            ->willReturn($entity);

        self::assertSame($entity, $resource->findOneBy(...$arguments->getArrayCopy()));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `findOneBy` method throws an exception if entity not found and exception bit is set')]
    public function testThatFindOneByThrowsAnExceptionIfEntityWasNotFound(): void
    {
        $this->expectException(NotFoundHttpException::class);
        $this->expectExceptionMessageIsOrContains('Not found');

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([], [])
            ->willReturn(null);

        $resource->findOneBy([], throwExceptionIfNotFound: true);
    }

    /**
     * @throws Throwable
     */
    #[TestDox(
        'Test that `findOneBy` method doesn\'t throw an exception if entity not found and exception bit is not set',
    )]
    public function testThatFindOneByDoesNotThrowAnExceptionIfEntityWasNotFound(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([], [])
            ->willReturn(null);

        self::assertNull($resource->findOneBy([]));
    }

    /**
     * @throws Throwable
     */
    #[TestDox("Test that `findOneBy` method doesn't throw an exception if entity is found and exception bit is set")]
    public function testThatFindOneByWontThrowAnExceptionIfEntityWasFound(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([], [])
            ->willReturn($entity);

        self::assertSame($entity, $resource->findOneBy([], throwExceptionIfNotFound: true));
    }

    /**
     * @param StringableArrayObject<covariant mixed> $expectedArguments
     * @param StringableArrayObject<covariant mixed> $arguments
     * @psalm-suppress MixedArgument
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatCountCallsExpectedRepositoryMethodWithCorrectParameters')]
    #[TestDox(
        'Test that `countAdvanced` method is called with `$expectedArguments` when using `$arguments` arguments.',
    )]
    public function testThatCountCallsExpectedRepositoryMethodWithCorrectParameters(
        StringableArrayObject $expectedArguments,
        StringableArrayObject $arguments,
    ): void {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('countAdvanced')
            ->with(...array_values($expectedArguments->getArrayCopy()))
            ->willReturn(10);

        self::assertSame(10, $resource->count(...$arguments->getArrayCopy()));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `save` method calls expected repository methods and returns expected value')]
    public function testThatSaveMethodCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('save')
            ->with($entity);

        self::assertSame($entity, $resource->save($entity, skipValidation: true));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `save` method throws an validation exception with invalid entity')]
    public function testThatSaveMethodThrowsValidationException(): void
    {
        $this->expectException(ValidatorException::class);

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->never())
            ->method('save');

        $resource->save($entity);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `create` method throws an validation exception with invalid DTO')]
    public function testThatCreateMethodThrowsAnErrorWithInvalidDto(): void
    {
        $this->expectException(ValidatorException::class);

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('getEntityName')
            ->willReturn(UserEntity::class);

        $resource->create(new UserDto());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `create` method calls expected repository and dto class methods')]
    public function testThatCreateMethodCallsExpectedMethods(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('getEntityName')
            ->willReturn(UserEntity::class);

        $repositoryMock
            ->expects($this->once())
            ->method('save');

        $validatorMock = $this->getMockBuilder(ValidatorInterface::class)->getMock();
        $constraintViolationListMock = $this->getMockBuilder(ConstraintViolationListInterface::class)->getMock();

        $constraintViolationListMock
            ->expects($this->exactly(2))
            ->method('count')
            ->willReturn(0);

        $validatorMock
            ->expects($this->exactly(2))
            ->method('validate')
            ->willReturn($constraintViolationListMock);

        $dtoMock = $this->getMockBuilder(UserDto::class)->getMock();

        $dtoMock->expects($this->once())
            ->method('update');

        $resource
            ->setValidator($validatorMock)
            ->create($dtoMock);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `update` method throws an exception if entity was not found')]
    public function testThatUpdateMethodThrowsAnExceptionIfEntityWasNotFound(): void
    {
        $this->expectException(NotFoundHttpException::class);
        $this->expectExceptionMessageIsOrContains('Not found');

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('find')
            ->with('some id')
            ->willReturn(null);

        $resource->update('some id', new UserDto());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `update` method calls expected repository methods')]
    public function testThatUpdateCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $dto = new UserDto();
        $entity = new UserEntity();

        $methods = [
            'setUsername' => 'username',
            'setFirstName' => 'first name',
            'setLastName' => 'last name',
            'setEmail' => 'test@test.com',
        ];

        foreach ($methods as $method => $value) {
            $dto->{$method}($value);
            $entity->{$method}($value);
        }

        $repositoryMock
            ->expects($this->exactly(2))
            ->method('find')
            ->with('some id')
            ->willReturn($entity);

        $repositoryMock
            ->expects($this->once())
            ->method('save')
            ->with($dto->update($entity));

        $resource->update('some id', $dto);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `delete` method calls expected repository methods and returns expected value')]
    public function testThatDeleteMethodCallsExpectedRepositoryMethod(): void
    {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $entity = new UserEntity();

        $repositoryMock
            ->expects($this->once())
            ->method('find')
            ->with('some id')
            ->willReturn($entity);

        $repositoryMock
            ->expects($this->once())
            ->method('remove')
            ->with($entity);

        self::assertSame($entity, $resource->delete('some id'));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that calling `delete` method throws an exception if entity was not found')]
    public function testThatDeleteMethodThrowsAnExceptionIfEntityWasNotFound(): void
    {
        $this->expectException(NotFoundHttpException::class);
        $this->expectExceptionMessageIsOrContains('Not found');

        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('find')
            ->with('some id')
            ->willReturn(null);

        $repositoryMock
            ->expects($this->never())
            ->method('remove');

        $resource->delete('some id');
    }

    /**
     * @param StringableArrayObject<covariant mixed> $expectedArguments
     * @param StringableArrayObject<covariant mixed> $arguments
     * @psalm-suppress MixedArgument
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetIdsCallsExpectedRepositoryMethodWithCorrectParameters')]
    #[TestDox('Test that `findIds` method is called with `$expectedArguments` when using `$arguments` arguments.')]
    public function testThatGetIdsCallsExpectedRepositoryMethodWithCorrectParameters(
        StringableArrayObject $expectedArguments,
        StringableArrayObject $arguments,
    ): void {
        [$resource, $repositoryMock] = $this->getResourceAndRepositoryMock();

        $repositoryMock
            ->expects($this->once())
            ->method('findIds')
            ->with(...array_values($expectedArguments->getArrayCopy()));

        $resource->getIds(...$arguments->getArrayCopy());
    }

    /**
     * @throws Throwable
     *
     * @phpstan-return array{0: UserResource, 1: MockObject&UserRepository}
     */
    private function getResourceAndRepositoryMock(): array
    {
        /** @var Registry $doctrine */
        $doctrine = self::getContainer()->get('doctrine');

        $repositoryMock = $this
            ->getMockBuilder(UserRepository::class)
            ->setConstructorArgs([$doctrine->getManager(), new ClassMetadata(UserEntity::class)])
            ->disableOriginalConstructor()
            ->getMock();

        return [
            $this->getResource($repositoryMock),
            $repositoryMock,
        ];
    }

    private function getResource(UserRepository $repositoryMock): UserResource
    {
        $roleHierarchyStub = self::createStub(RoleHierarchyInterface::class);
        $validator = self::getContainer()->get(ValidatorInterface::class);

        $resource = new UserResource($repositoryMock, new RolesService($roleHierarchyStub));
        $resource->setValidator($validator);

        return $resource;
    }

    /**
     * @return Generator<int, array{
     *     0: StringableArrayObject<covariant mixed>,
     *     1: StringableArrayObject<covariant mixed>
     * }>
     */
    public static function dataProviderTestThatCountCallsExpectedRepositoryMethodWithCorrectParameters(): Generator
    {
        yield [
            new StringableArrayObject([[], []]),
            new StringableArrayObject([null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], []]),
            new StringableArrayObject([['foo'], null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['bar']]),
            new StringableArrayObject([['foo'], ['bar']]),
        ];
    }

    /**
     * @return Generator<int, array{
     *     0: StringableArrayObject<covariant mixed>,
     *     1: StringableArrayObject<covariant mixed>
     * }>
     */
    public static function dataProviderTestThatFindCallsExpectedRepositoryMethodWithCorrectParameters(): Generator
    {
        yield [
            new StringableArrayObject([[], [], 0, 0, []]),
            new StringableArrayObject([null, null, null, null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], [], 0, 0, []]),
            new StringableArrayObject([['foo'], null, null, null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['foo'], 0, 0, []]),
            new StringableArrayObject([['foo'], ['foo'], null, null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['foo'], 1, 0, []]),
            new StringableArrayObject([['foo'], ['foo'], 1, null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['foo'], 1, 2, []]),
            new StringableArrayObject([['foo'], ['foo'], 1, 2, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['foo'], 1, 2, ['foo']]),
            new StringableArrayObject([['foo'], ['foo'], 1, 2, ['foo']]),
        ];
    }

    /**
     * @return Generator<int, array{
     *     0: StringableArrayObject<covariant mixed>,
     *     1: StringableArrayObject<covariant mixed>
     * }>
     */
    public static function dataProviderTestThatFindOneByCallsExpectedRepositoryMethodWithCorrectParameters(): Generator
    {
        yield [
            new StringableArrayObject([[], []]),
            new StringableArrayObject([[], null]),
        ];

        yield [
            new StringableArrayObject([['foo'], []]),
            new StringableArrayObject([['foo'], null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['bar']]),
            new StringableArrayObject([['foo'], ['bar']]),
        ];
    }

    /**
     * @return Generator<int, array{
     *     0: StringableArrayObject<covariant mixed>,
     *     1: StringableArrayObject<covariant mixed>
     * }>
     */
    public static function dataProviderTestThatGetIdsCallsExpectedRepositoryMethodWithCorrectParameters(): Generator
    {
        yield [
            new StringableArrayObject([[], []]),
            new StringableArrayObject([null, null]),
        ];

        yield [
            new StringableArrayObject([['foo'], []]),
            new StringableArrayObject([['foo'], null]),
        ];

        yield [
            new StringableArrayObject([['foo'], ['bar']]),
            new StringableArrayObject([['foo'], ['bar']]),
        ];
    }
}
