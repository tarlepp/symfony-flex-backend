<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Resource/LogLoginFailureResourceTest.php
 */

namespace App\Tests\Integration\Resource;

use App\Entity\Interfaces\EntityInterface;
use App\Entity\LogLoginFailure;
use App\Entity\User;
use App\Repository\BaseRepository;
use App\Repository\LogLoginFailureRepository;
use App\Resource\LogLoginFailureResource;
use App\Rest\RestResource;
use App\Tests\Integration\TestCase\ResourceTestCase;
use DateTimeImmutable;
use Override;
use PHPUnit\Framework\MockObject\MockObject;
use Throwable;

final class LogLoginFailureResourceTest extends ResourceTestCase
{
    /**
     * @var class-string<EntityInterface>
     */
    #[Override]
    protected string $entityClass = LogLoginFailure::class;

    /**
     * @var class-string<BaseRepository>
     */
    #[Override]
    protected string $repositoryClass = LogLoginFailureRepository::class;

    /**
     * @var class-string<RestResource>
     */
    #[Override]
    protected string $resourceClass = LogLoginFailureResource::class;

    /**
     * @throws Throwable
     */
    public function testThatResetMethodCallsExpectedRepositoryMethod(): void
    {
        $repository = $this->getRepository();

        $user = new User()
            ->setUsername('username');

        $repository
            ->expects($this->once())
            ->method('clear')
            ->with($user)
            ->willReturn(0);

        new LogLoginFailureResource($repository)
            ->reset($user);
    }

    /**
     * @throws Throwable
     */
    public function testThatCountSinceMethodCallsExpectedRepositoryMethod(): void
    {
        $repository = $this->getRepository();
        $since = new DateTimeImmutable();

        $repository
            ->expects($this->once())
            ->method('countSince')
            ->with('user-id', $since)
            ->willReturn(5);

        self::assertSame(5, new LogLoginFailureResource($repository)->countSince('user-id', $since));
    }

    /**
     * @phpstan-return MockObject&LogLoginFailureRepository
     */
    private function getRepository(): MockObject
    {
        return $this->getMockBuilder(LogLoginFailureRepository::class)->disableOriginalConstructor()->getMock();
    }
}
