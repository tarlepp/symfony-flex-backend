<?php
declare(strict_types = 1);

/**
 * /src/Repository/Interfaces/BaseRepositoryInterface.php
 */

namespace App\Repository\Interfaces;

use App\Entity\Interfaces\EntityInterface;
use Doctrine\DBAL\LockMode;
use Doctrine\ORM\AbstractQuery;
use Doctrine\ORM\EntityManager;
use Doctrine\ORM\Exception\ORMException;
use Doctrine\ORM\Mapping\AssociationMapping;
use Doctrine\ORM\Mapping\ClassMetadata;
use Doctrine\ORM\NonUniqueResultException;
use Doctrine\ORM\NoResultException;
use Doctrine\ORM\OptimisticLockException;
use Doctrine\ORM\QueryBuilder;
use Doctrine\ORM\TransactionRequiredException;
use InvalidArgumentException;
use Throwable;

/**
 * @template-covariant TEntity of EntityInterface
 */
interface BaseRepositoryInterface
{
    /**
     * Getter method for entity name.
     */
    public function getEntityName(): string;

    /**
     * Getter method for search columns of current entity.
     *
     * @return array<int, string>
     */
    public function getSearchColumns(): array;

    /**
     * Gets a reference to the entity identified by the given type and
     * identifier without actually loading it, if the entity is not yet loaded.
     *
     * @throws ORMException
     */
    public function getReference(string $id): ?object;

    /**
     * Gets all association mappings of the class.
     *
     * @return array<string, AssociationMapping>
     */
    public function getAssociations(): array;

    /**
     * Returns the ORM metadata descriptor for a class.
     *
     * @return ClassMetadata<object>
     */
    public function getClassMetaData(): ClassMetadata;

    /**
     * Getter method for EntityManager for current entity.
     */
    public function getEntityManager(): EntityManager;

    /**
     * Method to create new query builder for current entity.
     */
    public function createQueryBuilder(?string $alias = null, ?string $indexBy = null): QueryBuilder;

    /**
     * Wrapper for default Doctrine repository find method.
     *
     * @psalm-param LockMode::*|null $lockMode
     *
     * @return TEntity|null
     *
     * @throws ORMException
     * @throws OptimisticLockException
     * @throws TransactionRequiredException
     */
    public function find(
        string $id,
        LockMode|int|null $lockMode = null,
        ?int $lockVersion = null,
    ): ?EntityInterface;

    /**
     * Advanced version of find method, with this you can process query as you
     * like, eg. add joins and callbacks to modify / optimize current query.
     *
     * @param string|AbstractQuery::HYDRATE_*|null $hydrationMode
     *
     * @return TEntity|array<int|string, mixed>|null
     *
     * @throws NonUniqueResultException
     */
    public function findAdvanced(string $id, string|int|null $hydrationMode = null): null|array|EntityInterface;

    /**
     * Wrapper for default Doctrine repository findOneBy method.
     *
     * @param array<string, mixed> $criteria
     * @param array<string, 'ASC'|'asc'|'DESC'|'desc'>|null $orderBy
     *
     * @return TEntity|null
     */
    public function findOneBy(array $criteria, ?array $orderBy = null): ?object;

    /**
     * Wrapper for default Doctrine repository findBy method.
     *
     * @param array<string, mixed> $criteria
     * @param array<string, 'ASC'|'asc'|'DESC'|'desc'>|null $orderBy
     *
     * @return list<TEntity>
     */
    public function findBy(array $criteria, ?array $orderBy = null, ?int $limit = null, ?int $offset = null): array;

    /**
     * Generic replacement for basic 'findBy' method if/when you want to use
     * generic LIKE search.
     *
     * @codeCoverageIgnore This is needed because variables are multiline
     *
     * @param array<int|string, mixed> $criteria
     * @param array<string, string>|null $orderBy
     * @param array<string, array<int, string>|string>|null $search
     *
     * @return array<int, TEntity>
     *
     * @throws Throwable
     */
    public function findByAdvanced(
        array $criteria,
        ?array $orderBy = null,
        ?int $limit = null,
        ?int $offset = null,
        ?array $search = null,
    ): array;

    /**
     * Wrapper for default Doctrine repository findAll method.
     *
     * @return list<TEntity>
     */
    public function findAll(): array;

    /**
     * Repository method to fetch current entity id values from database and
     * return those as an array.
     *
     * @param array<int|string, mixed>|null $criteria
     * @param array<string, array<int, string>|string>|null $search
     *
     * @return array<int, string>
     *
     * @throws InvalidArgumentException
     */
    public function findIds(?array $criteria = null, ?array $search = null): array;

    /**
     * Generic count method to determine count of entities for specified
     * criteria and search term(s).
     *
     * @param array<int|string, mixed>|null $criteria
     * @param array<string, array<int, string>|string>|null $search
     *
     * @throws InvalidArgumentException
     * @throws NonUniqueResultException
     * @throws NoResultException
     */
    public function countAdvanced(?array $criteria = null, ?array $search = null): int;

    /**
     * Helper method to 'reset' repository entity table - in other words delete
     * all records - so be carefully with this...
     */
    public function reset(): int;

    /**
     * Helper method to persist specified entity to database.
     *
     * @return self<TEntity>
     *
     * @throws ORMException
     * @throws OptimisticLockException
     */
    public function save(EntityInterface $entity, ?bool $flush = null): self;

    /**
     * Helper method to remove specified entity from database.
     *
     * @return self<TEntity>
     *
     * @throws ORMException
     * @throws OptimisticLockException
     */
    public function remove(EntityInterface $entity, ?bool $flush = null): self;

    /**
     * With this method you can attach some custom functions for generic REST
     * API find / count queries.
     */
    public function processQueryBuilder(QueryBuilder $queryBuilder): void;

    /**
     * Adds left join to current QueryBuilder query.
     *
     * @note Requires processJoins() to be run
     *
     * @see QueryBuilder::leftJoin() for parameters
     *
     * @param array<int, scalar> $parameters
     *
     * @return self<TEntity>
     *
     * @throws InvalidArgumentException
     */
    public function addLeftJoin(array $parameters): self;

    /**
     * Adds inner join to current QueryBuilder query.
     *
     * @note Requires processJoins() to be run
     *
     * @see QueryBuilder::innerJoin() for parameters
     *
     * @param array<int, scalar> $parameters
     *
     * @return self<TEntity>
     *
     * @throws InvalidArgumentException
     */
    public function addInnerJoin(array $parameters): self;

    /**
     * Method to add callback to current query builder instance which is
     * calling 'processQueryBuilder' method. By default this method is called
     * from following core methods:
     *  - countAdvanced
     *  - findByAdvanced
     *  - findIds
     *
     * Note that every callback will get 'QueryBuilder' as in first parameter.
     *
     * @param array<int, mixed>|null $args
     *
     * @return self<TEntity>
     */
    public function addCallback(callable $callable, ?array $args = null): self;
}
