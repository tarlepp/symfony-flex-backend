<?php
declare(strict_types = 1);

namespace App\Tests\Functional\Repository;

use App\Entity\DateDimension;
use App\Enum\Role as RoleEnum;
use App\Repository\DateDimensionRepository;
use App\Repository\RepositoryPersistence;
use App\Repository\RoleRepository;
use App\Resource\ApiKeyResource;
use App\Resource\LogRequestResource;
use App\Resource\UserResource;
use App\Utils\RequestLogger;
use DateTimeImmutable;
use PHPUnit\Framework\Attributes\TestDox;
use Psr\Log\LoggerInterface;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

final class PersistenceBoundaryTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Discarding a managed entity clears unrelated pending changes without flushing them')]
    public function testDiscardManagedChangesClearsTheWholeUnitOfWork(): void
    {
        $roles = self::getContainer()->get(RoleRepository::class);
        $entity = $roles->find(RoleEnum::ADMIN->value);
        $other = $roles->find(RoleEnum::USER->value);
        self::assertNotNull($entity);
        self::assertNotNull($other);
        $original = $entity->getDescription();
        $otherOriginal = $other->getDescription();
        $roles->save($entity->setDescription('pending change'), false);
        $roles->save($other->setDescription('other pending change'), false);

        RepositoryPersistence::discardManagedChangesFor($roles, $entity->getId());
        $roles->getEntityManager()->flush();

        self::assertSame($original, $roles->find($entity->getId())?->getDescription());
        self::assertSame($otherOriginal, $roles->find($other->getId())?->getDescription());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A missing entity does not clear unrelated pending changes')]
    public function testDiscardForMissingEntityPreservesPendingChanges(): void
    {
        $roles = self::getContainer()->get(RoleRepository::class);
        $entity = $roles->find(RoleEnum::ADMIN->value);
        self::assertNotNull($entity);
        $original = $entity->getDescription();
        $roles->save($entity->setDescription('pending change'), false);

        try {
            RepositoryPersistence::discardManagedChangesFor($roles, 'missing-role');
            $roles->getEntityManager()->flush();
            RepositoryPersistence::clearManagedEntities($roles);
            self::assertSame('pending change', $roles->find($entity->getId())?->getDescription());
        } finally {
            $reloaded = $roles->find($entity->getId());
            self::assertNotNull($reloaded);
            $roles->save($reloaded->setDescription($original));
        }
    }

    /**
     * @throws Throwable
     */
    #[TestDox('Request logging persists its audit record without flushing an unrelated pending change')]
    public function testRequestLoggingDoesNotFlushPendingChanges(): void
    {
        $roles = self::getContainer()->get(RoleRepository::class);
        $logs = self::getContainer()->get(LogRequestResource::class);
        $role = $roles->find(RoleEnum::ADMIN->value);
        self::assertNotNull($role);
        $original = $role->getDescription();
        $roles->save($role->setDescription('pending change'), false);
        $count = $logs->getRepository()->countAdvanced();
        $logger = new RequestLogger(
            $logs,
            self::getContainer()->get(UserResource::class),
            self::getContainer()->get(ApiKeyResource::class),
            self::getContainer()->get(LoggerInterface::class),
            [],
        );

        $logger->setRequest(Request::create('/persistence-boundary-test'))
            ->setResponse(new Response())
            ->handle();

        self::assertSame($count + 1, $logs->getRepository()->countAdvanced());
        self::assertSame($original, $roles->find($role->getId())?->getDescription());
    }

    /**
     * @throws Throwable
     */
    #[TestDox('A flush-and-clear batch persists queued date entities')]
    public function testFlushAndClearPersistsQueuedDates(): void
    {
        $dates = self::getContainer()->get(DateDimensionRepository::class);
        $date = new DateDimension(new DateTimeImmutable('2001-02-03'));
        $dates->save($date, false);

        try {
            $dates->flushAndClearManagedEntities();
            self::assertNotNull($dates->find($date->getId()));
        } finally {
            $saved = $dates->find($date->getId());
            if ($saved !== null) {
                $dates->remove($saved);
            }
        }
    }
}
