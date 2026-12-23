<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Form/DataTransformer/UserGroupTransformerTest.php
 */

namespace App\Tests\Integration\Form\DataTransformer;

use App\Entity\UserGroup;
use App\Form\DataTransformer\UserGroupTransformer;
use App\Resource\UserGroupResource;
use App\Tests\Utils\StringableArrayObject;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\MockObject\MockObject;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Form\Exception\TransformationFailedException;
use Throwable;

final class UserGroupTransformerTest extends KernelTestCase
{
    /**
     * @param StringableArrayObject<covariant string> $expected
     * @param StringableArrayObject<covariant UserGroup|StringableArrayObject<string>>|null $input
     */
    #[DataProvider('dataProviderTestThatTransformReturnsExpected')]
    #[TestDox('Test that `transform` method returns `$expected` when using `$input` as input')]
    public function testThatTransformReturnsExpected(
        StringableArrayObject $expected,
        ?StringableArrayObject $input,
    ): void {
        $resourceStub = self::createStub(UserGroupResource::class);

        $transformer = new UserGroupTransformer($resourceStub);

        $transformResult = $transformer->transform($input?->getArrayCopy());

        self::assertSame(
            $expected->getArrayCopy(),
            $transformResult,
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `reverseTransform` method calls expected resource methods')]
    public function testThatReverseTransformCallsExpectedResourceMethods(): void
    {
        $resourceMock = $this->getUserGroupResourceMock();

        $entity1 = new UserGroup();
        $entity2 = new UserGroup();

        $resourceMock
            ->expects($this->exactly(2))
            ->method('findOne')
            ->willReturnOnConsecutiveCalls($entity1, $entity2);

        new UserGroupTransformer($resourceMock)
            ->reverseTransform(['1', '2']);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `reverseTransform` throws an exception for non-existing user group id')]
    public function testThatReverseTransformThrowsAnException(): void
    {
        $this->expectException(TransformationFailedException::class);
        $this->expectExceptionMessageIsOrContains('User group with id "2" does not exist!');

        $resourceMock = $this->getUserGroupResourceMock();

        $entity = new UserGroup();

        $resourceMock
            ->expects($this->exactly(2))
            ->method('findOne')
            ->willReturnOnConsecutiveCalls($entity, null);

        new UserGroupTransformer($resourceMock)
            ->reverseTransform(['1', '2']);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `reverseTransform` method returns expected `UserGroup` entities')]
    public function testThatReverseTransformReturnsExpected(): void
    {
        $resourceMock = $this->getUserGroupResourceMock();

        $entity1 = new UserGroup();
        $entity2 = new UserGroup();

        $resourceMock
            ->expects($this->exactly(2))
            ->method('findOne')
            ->willReturnOnConsecutiveCalls($entity1, $entity2);

        $transformer = new UserGroupTransformer($resourceMock);

        self::assertSame([$entity1, $entity2], $transformer->reverseTransform(['1', '2']));
    }

    /**
     * @phpstan-return  MockObject&UserGroupResource
     */
    private function getUserGroupResourceMock(): MockObject
    {
        return $this
            ->getMockBuilder(UserGroupResource::class)
            ->disableOriginalConstructor()
            ->getMock();
    }

    /**
     * @return Generator<
     *     int,
     *     array{
     *         0: StringableArrayObject<covariant string>,
     *         1: ?StringableArrayObject<covariant UserGroup|StringableArrayObject<string>>
     *     }
     * >
     */
    public static function dataProviderTestThatTransformReturnsExpected(): Generator
    {
        yield [new StringableArrayObject([]), null];

        $entity = new UserGroup();

        yield [new StringableArrayObject([$entity->getId()]), new StringableArrayObject([$entity])];

        $stringable = new StringableArrayObject(['group-id']);

        yield [new StringableArrayObject([(string)$stringable]), new StringableArrayObject([$stringable])];
    }
}
