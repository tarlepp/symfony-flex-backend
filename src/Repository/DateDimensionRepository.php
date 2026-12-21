<?php
declare(strict_types = 1);

/**
 * /src/Repository/DateDimensionRepository.php
 */

namespace App\Repository;

use App\Entity\DateDimension as Entity;
use App\Rest\RepositoryHelper;
use App\Rest\UuidTypeResolver;
use Doctrine\DBAL\LockMode;
use Doctrine\Persistence\ManagerRegistry;
use Override;

/**
 * @extends BaseRepository<Entity>
 * @codingStandardsIgnoreStart
 *
 * @method Entity|null find(string $id, LockMode|int|null $lockMode = null, ?int $lockVersion = null)
 * @method Entity|null findAdvanced(string $id, string | int | null $hydrationMode = null)
 * @method Entity|null findOneBy(array $criteria, ?array $orderBy = null)
 * @method list<Entity> findBy(array $criteria, ?array $orderBy = null, ?int $limit = null, ?int $offset = null)
 * @method list<Entity> findByAdvanced(array $criteria, ?array $orderBy = null, ?int $limit = null, ?int $offset = null, ?array $search = null)
 * @method list<Entity> findAll()
 *
 * @codingStandardsIgnoreEnd
 */
class DateDimensionRepository extends BaseRepository
{
    /**
     * @psalm-var class-string
     */
    #[Override]
    protected static string $entityName = Entity::class;

    public function __construct(
        #[Override]
        protected ManagerRegistry $managerRegistry,
        #[Override]
        protected RepositoryHelper $repositoryHelper,
        #[Override]
        protected UuidTypeResolver $uuidTypeResolver,
    ) {
    }

    public function flushAndClearManagedEntities(): void
    {
        $manager = $this->getEntityManager();
        $manager->flush();
        $manager->clear();
    }
}
