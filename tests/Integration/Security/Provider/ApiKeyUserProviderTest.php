<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Security/Provider/ApiKeyUserProviderTest.php
 */

namespace App\Tests\Integration\Security\Provider;

use App\Entity\ApiKey;
use App\Entity\User as UserEntity;
use App\Repository\ApiKeyRepository;
use App\Security\ApiKeyUser;
use App\Security\Provider\ApiKeyUserProvider;
use App\Security\RolesService;
use DateTimeImmutable;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use stdClass;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Security\Core\Exception\UnsupportedUserException;
use Symfony\Component\Security\Core\Exception\UserNotFoundException;
use Symfony\Component\Security\Core\User\InMemoryUser;
use Symfony\Component\Security\Core\User\UserInterface;
use Throwable;
use function hash;

final class ApiKeyUserProviderTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatSupportClassReturnsExpected')]
    #[TestDox('Test that `supportsClass` method returns `$expected` when using `$input` as input')]
    public function testThatSupportClassReturnsExpected(bool $expected, mixed $input): void
    {
        $apiKeyRepositoryStub = self::createStub(ApiKeyRepository::class);
        $rolesServiceStub = self::createStub(RolesService::class);

        $provider = new ApiKeyUserProvider($apiKeyRepositoryStub, $rolesServiceStub);

        self::assertSame($expected, $provider->supportsClass((string)$input));
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `refreshUser` method throws an exception')]
    public function testThatRefreshUserThrowsAnException(): void
    {
        $apiKeyRepositoryStub = self::createStub(ApiKeyRepository::class);
        $rolesServiceStub = self::createStub(RolesService::class);

        $this->expectException(UnsupportedUserException::class);
        $this->expectExceptionMessageIsOrContains('API key cannot refresh user');

        $user = new InMemoryUser('username', 'password');

        new ApiKeyUserProvider($apiKeyRepositoryStub, $rolesServiceStub)
            ->refreshUser($user);
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `loadUserByIdentifier` method throws an exception when API key is not found')]
    public function testThatLoadUserByIdentifierThrowsAnException(): void
    {
        $apiKeyRepositoryMock = $this->getMockBuilder(ApiKeyRepository::class)
            ->disableOriginalConstructor()
            ->getMock();

        $rolesServiceStub = self::createStub(RolesService::class);

        $apiKeyRepositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([
                'tokenHash' => hash('sha256', 'guid'),
            ])
            ->willReturn(null);

        $this->expectException(UserNotFoundException::class);
        $this->expectExceptionMessageIsOrContains('API key is not valid');

        new ApiKeyUserProvider($apiKeyRepositoryMock, $rolesServiceStub)
            ->loadUserByIdentifier('guid');
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `loadUserByIdentifier` method returns expected `ApiKeyUser` instance')]
    public function testThatLoadUserByIdentifierCreatesExpectedApiKeyUser(): void
    {
        $apiKeyRepositoryMock = $this->getMockBuilder(ApiKeyRepository::class)
            ->disableOriginalConstructor()
            ->getMock();

        $rolesServiceStub = self::createStub(RolesService::class);

        $apiKey = new ApiKey();

        $apiKeyRepositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([
                'tokenHash' => hash('sha256', 'guid'),
            ])
            ->willReturn($apiKey);

        $user = new ApiKeyUserProvider($apiKeyRepositoryMock, $rolesServiceStub)
            ->loadUserByIdentifier('guid');

        self::assertSame($apiKey->getId(), $user->getApiKeyIdentifier());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getApiKeyForToken` method calls expected repository methods')]
    public function testThatGetApiKeyForTokenCallsExpectedRepositoryMethod(): void
    {
        $apiKeyRepositoryMock = $this->getMockBuilder(ApiKeyRepository::class)
            ->disableOriginalConstructor()
            ->getMock();

        $rolesServiceStub = self::createStub(RolesService::class);

        $apiKeyRepositoryMock
            ->expects($this->once())
            ->method('findOneBy')
            ->with([
                'tokenHash' => hash('sha256', 'some_token'),
            ])
            ->willReturn(null);

        new ApiKeyUserProvider($apiKeyRepositoryMock, $rolesServiceStub)
            ->getApiKeyForToken('some_token');
    }

    /**
     * @throws Throwable
     */
    #[DataProvider('dataProviderTestThatGetApiKeyForTokenChecksExpiration')]
    #[TestDox('Test that `getApiKeyForToken` method finds API key `$expected` when it expires `$expiresAt`')]
    public function testThatGetApiKeyForTokenChecksExpiration(bool $expected, ?string $expiresAt): void
    {
        $apiKeyRepositoryStub = self::createStub(ApiKeyRepository::class);
        $rolesServiceStub = self::createStub(RolesService::class);

        $apiKey = new ApiKey()
            ->setExpiresAt($expiresAt === null ? null : new DateTimeImmutable($expiresAt));

        $apiKeyRepositoryStub
            ->method('findOneBy')
            ->willReturn($apiKey);

        self::assertSame(
            $expected ? $apiKey : null,
            new ApiKeyUserProvider($apiKeyRepositoryStub, $rolesServiceStub)
                ->getApiKeyForToken('some_token'),
        );
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Test that `getApiKeyForUser` method finds API key by its id')]
    public function testThatGetApiKeyForUserCallsExpectedRepositoryMethod(): void
    {
        $apiKeyRepositoryMock = $this->getMockBuilder(ApiKeyRepository::class)
            ->disableOriginalConstructor()
            ->getMock();

        $apiKey = new ApiKey();

        $apiKeyRepositoryMock
            ->expects($this->once())
            ->method('find')
            ->with($apiKey->getId())
            ->willReturn($apiKey);

        self::assertSame(
            $apiKey,
            new ApiKeyUserProvider($apiKeyRepositoryMock, self::createStub(RolesService::class))
                ->getApiKeyForUser(new ApiKeyUser($apiKey, [])),
        );
    }

    /**
     * @return Generator<int, array{0: bool, 1: bool|string|int}>
     */
    public static function dataProviderTestThatSupportClassReturnsExpected(): Generator
    {
        yield [false, true];
        yield [false, 'foobar'];
        yield [false, 123];
        yield [false, stdClass::class];
        yield [false, UserInterface::class];
        yield [false, UserEntity::class];
        yield [true, ApiKeyUser::class];
    }

    /**
     * @return Generator<string, array{0: bool, 1: string|null}>
     */
    public static function dataProviderTestThatGetApiKeyForTokenChecksExpiration(): Generator
    {
        yield 'never' => [true, null];
        yield 'later' => [true, '+1 minute'];
        yield 'now' => [false, 'now'];
        yield 'earlier' => [false, '-1 minute'];
    }
}
