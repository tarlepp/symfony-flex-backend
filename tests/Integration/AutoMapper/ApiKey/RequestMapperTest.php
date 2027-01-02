<?php
declare(strict_types = 1);

/**
 * /tests/Integration/AutoMapper/ApiKey/RequestMapperTest.php
 */

namespace App\Tests\Integration\AutoMapper\ApiKey;

use App\AutoMapper\ApiKey\RequestMapper;
use App\AutoMapper\RestRequestMapper;
use App\DTO\ApiKey as DTO;
use App\Entity\UserGroup;
use App\Resource\UserGroupResource;
use App\Tests\Integration\TestCase\RestRequestMapperTestCase;
use Generator;
use Override;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\MockObject\MockObject;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpKernel\Exception\BadRequestHttpException;
use Throwable;
use function class_exists;

final class RequestMapperTest extends RestRequestMapperTestCase
{
    /**
     * @var array<int, class-string>
     */
    #[Override]
    protected static array $restDtoClasses = [
        DTO\ApiKey::class,
        DTO\ApiKeyCreate::class,
        DTO\ApiKeyUpdate::class,
        DTO\ApiKeyPatch::class,
    ];

    /**
     * @param class-string $dtoClass
     *
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatTransformUserGroupsCallsExpectedResourceMethod')]
    #[TestDox('Test that `transformUserGroups` calls expected resource method when processing `$dtoClass` DTO object')]
    public function testThatTransformUserGroupsCallsExpectedResourceMethod(string $dtoClass): void
    {
        $resourceMock = $this->getResourceMock();
        $requestMapper = new RequestMapper($resourceMock);
        $userGroup = new UserGroup();

        $resourceMock
            ->expects($this->once())
            ->method('getReference')
            ->with($userGroup->getId())
            ->willReturn($userGroup);

        $request = new Request([], [
            'userGroups' => [$userGroup->getId()],
        ]);

        self::assertTrue(class_exists($dtoClass));

        /** @psalm-suppress MixedMethodCall */
        $dto = $requestMapper->mapToObject($request, new $dtoClass());

        self::assertInstanceOf(DTO\ApiKey::class, $dto);
        self::assertSame([$userGroup], $dto->getUserGroups());
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatExpiresAtIsMapped')]
    #[TestDox('Test that `expiresAt` value `$input` is mapped to `$expected`')]
    public function testThatExpiresAtIsMapped(?string $expected, ?string $input): void
    {
        $dto = $this->getRequestMapper()
            ->mapToObject(new Request([], [
                'expiresAt' => $input,
            ]), new DTO\ApiKeyPatch());

        self::assertInstanceOf(DTO\ApiKey::class, $dto);
        self::assertSame($expected, $dto->getExpiresAt()?->format('Y-m-d H:i:s.v e'));
        self::assertSame(['expiresAt'], $dto->getVisited());
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatInvalidExpiresAtThrowsAnException')]
    #[TestDox('Test that invalid `expiresAt` value `$input` throws an exception')]
    public function testThatInvalidExpiresAtThrowsAnException(bool|int|string $input): void
    {
        $this->expectException(BadRequestHttpException::class);
        $this->expectExceptionMessageIsOrContains('Invalid `expiresAt` value');

        $this->getRequestMapper()
            ->mapToObject(new Request([], [
                'expiresAt' => $input,
            ]), new DTO\ApiKeyPatch());
    }

    /**
     * @phpstan-return MockObject&UserGroupResource
     */
    #[Override]
    protected function getResourceMock(): MockObject
    {
        return $this->getMockBuilder(UserGroupResource::class)
            ->disableOriginalConstructor()
            ->getMock();
    }

    #[Override]
    protected function getRequestMapper(): RestRequestMapper
    {
        return new RequestMapper(self::createStub(UserGroupResource::class));
    }

    /**
     * @return Generator<int, array{0: class-string}>
     */
    public static function dataProviderTestThatTransformUserGroupsCallsExpectedResourceMethod(): Generator
    {
        foreach (static::$restDtoClasses as $dtoClass) {
            yield [$dtoClass];
        }
    }

    /**
     * @return Generator<int, array{0: string|null, 1: string|null}>
     */
    public static function dataProviderTestThatExpiresAtIsMapped(): Generator
    {
        yield [null, null];
        yield ['2100-01-01 00:00:00.000 UTC', '2100-01-01T00:00:00Z'];
        yield ['2099-12-31 22:00:00.000 UTC', '2100-01-01T00:00:00+02:00'];
        yield ['2100-01-01 00:00:00.123 UTC', '2100-01-01T00:00:00.123Z'];
    }

    /**
     * @return Generator<int, array{0: bool|int|string}>
     */
    public static function dataProviderTestThatInvalidExpiresAtThrowsAnException(): Generator
    {
        yield [''];
        yield ['tomorrow'];
        yield ['2100-01-01'];
        yield ['2100-01-01T00:00:00'];
        yield ['2100-02-31T00:00:00Z'];
        yield ['9999-12-31T23:59:59-01:00'];
        yield ['0999-12-31T23:59:59Z'];
        yield [4102444800];
        yield [true];
    }
}
