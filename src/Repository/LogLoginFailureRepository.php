<?php
declare(strict_types = 1);

/**
 * /src/Repository/LogLoginFailureRepository.php
 */

namespace App\Repository;

use App\Entity\LogLoginFailure as Entity;
use App\Entity\User;
use App\Rest\RepositoryHelper;
use App\Rest\UuidTypeResolver;
use DateTimeImmutable;
use Doctrine\DBAL\LockMode;
use Doctrine\DBAL\Types\Types;
use Doctrine\Persistence\ManagerRegistry;
use Override;
use Ramsey\Uuid\Doctrine\UuidBinaryOrderedTimeType;
use Throwable;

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
class LogLoginFailureRepository extends BaseRepository
{
    /**
     * @var class-string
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

    /**
     * Method to clear specified user login failures.
     */
    public function clear(User $user): int
    {
        // Create query builder and define delete query
        $queryBuilder = $this
            ->createQueryBuilder('logLoginFailure')
            ->delete()
            ->where('logLoginFailure.user = :user')
            ->setParameter('user', $user->getId(), UuidBinaryOrderedTimeType::NAME);

        // Return deleted row count
        return (int)$queryBuilder->getQuery()
            ->execute();
    }

    /**
     * Method to count login failures of specified user after specified time, which must be in UTC.
     *
     * @throws Throwable
     */
    public function countSince(string $userId, DateTimeImmutable $since): int
    {
        $queryBuilder = $this
            ->createQueryBuilder('logLoginFailure')
            ->select('COUNT(logLoginFailure.id)')
            ->where('logLoginFailure.user = :user')
            ->andWhere('logLoginFailure.timestamp > :since')
            ->setParameter('user', $userId, UuidBinaryOrderedTimeType::NAME)
            ->setParameter('since', $since, Types::DATETIME_IMMUTABLE);

        return (int)$queryBuilder->getQuery()
            ->getSingleScalarResult();
    }
}
