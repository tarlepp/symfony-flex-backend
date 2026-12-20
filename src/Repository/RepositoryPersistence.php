<?php
declare(strict_types = 1);

namespace App\Repository;

use App\Repository\Interfaces\BaseRepositoryInterface;
use Doctrine\ORM\UnitOfWork;

final class RepositoryPersistence
{
    /**
     * @param BaseRepositoryInterface<*> $repository
     */
    public static function clearManagedEntities(BaseRepositoryInterface $repository): void
    {
        $repository->getEntityManager()->clear();
    }

    /**
     * @param BaseRepositoryInterface<*> $repository
     */
    public static function discardManagedChangesFor(BaseRepositoryInterface $repository, string $id): void
    {
        $manager = $repository->getEntityManager();
        $entity = $repository->find($id);

        if ($entity !== null && $manager->getUnitOfWork()->getEntityState($entity) === UnitOfWork::STATE_MANAGED) {
            $manager->clear();
        }
    }
}
