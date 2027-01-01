<?php
declare(strict_types = 1);

/**
 * /src/Repository/UserGroupRepository.php
 */

namespace App\Repository;

use App\Entity\UserGroup as Entity;
use App\Rest\RepositoryHelper;
use App\Rest\UuidTypeResolver;
use Doctrine\DBAL\LockMode;
use Doctrine\ORM\QueryBuilder;
use Doctrine\Persistence\ManagerRegistry;
use Override;
use function in_array;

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
class UserGroupRepository extends BaseRepository
{
    /**
     * @var class-string
     */
    #[Override]
    protected static string $entityName = Entity::class;

    /**
     * @var array<int, string>
     */
    #[Override]
    protected static array $searchColumns = ['role.id', 'name'];

    public function __construct(
        #[Override]
        protected ManagerRegistry $managerRegistry,
        #[Override]
        protected RepositoryHelper $repositoryHelper,
        #[Override]
        protected UuidTypeResolver $uuidTypeResolver,
    ) {
    }

    #[Override]
    public function processQueryBuilder(QueryBuilder $queryBuilder): void
    {
        parent::processQueryBuilder($queryBuilder);

        // The `role.id` search column needs this join, unless the caller has already added it. A user group always has
        // a role, so an inner join does not exclude any groups.
        if (!in_array('role', $queryBuilder->getAllAliases(), true)) {
            $queryBuilder->innerJoin('entity.role', 'role');
        }
    }
}
