<?php
declare(strict_types = 1);

/**
 * /src/Repository/BaseRepository.php
 */

namespace App\Repository;

use App\Entity\Interfaces\EntityInterface;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Repository\Traits\RepositoryMethodsTrait;
use App\Repository\Traits\RepositoryWrappersTrait;
use App\Rest\RepositoryHelper;
use App\Rest\UuidTypeResolver;
use Doctrine\ORM\EntityManager;
use Doctrine\ORM\QueryBuilder;
use Doctrine\Persistence\ManagerRegistry;
use Override;
use Symfony\Component\DependencyInjection\Attribute\AutoconfigureTag;
use function array_unshift;
use function hash;
use function implode;
use function in_array;
use function serialize;
use function spl_object_id;

/**
 * @template TEntity of EntityInterface
 * @implements BaseRepositoryInterface<TEntity>
 */
#[AutoconfigureTag('app.rest.repository')]
#[AutoconfigureTag('app.stopwatch')]
abstract class BaseRepository implements BaseRepositoryInterface
{
    /** @use RepositoryMethodsTrait<TEntity> */
    use RepositoryMethodsTrait;
    use RepositoryWrappersTrait;

    private const string INNER_JOIN = 'innerJoin';
    private const string LEFT_JOIN = 'leftJoin';

    /**
     * @var class-string
     */
    protected static string $entityName;

    /**
     * @var array<int, string>
     */
    protected static array $searchColumns = [];
    protected static EntityManager $entityManager;

    protected ManagerRegistry $managerRegistry;
    protected RepositoryHelper $repositoryHelper;
    protected UuidTypeResolver $uuidTypeResolver;

    /**
     * Joins that need to attach to queries, this is needed for to prevent duplicate joins on those.
     *
     * @var array<string, array<array<int, scalar>>>
     */
    private array $joins = [
        self::INNER_JOIN => [],
        self::LEFT_JOIN => [],
    ];

    /**
     * @var array<string, array<int, string>>
     */
    private array $processedJoins = [
        self::INNER_JOIN => [],
        self::LEFT_JOIN => [],
    ];

    /**
     * @var array<int, array{0: callable, 1: array<mixed>}>
     */
    private array $callbacks = [];

    /**
     * @var array<int, string>
     */
    private array $processedCallbacks = [];

    /**
     * @return class-string
     */
    #[Override]
    public function getEntityName(): string
    {
        return static::$entityName;
    }

    #[Override]
    public function getSearchColumns(): array
    {
        return static::$searchColumns;
    }

    /**
     * @return self<TEntity>
     */
    #[Override]
    public function save(EntityInterface $entity, ?bool $flush = null): self
    {
        $flush ??= true;

        // Persist on database
        $this->getEntityManager()
            ->persist($entity);

        if ($flush) {
            $this->getEntityManager()
                ->flush();
        }

        return $this;
    }

    /**
     * @return self<TEntity>
     */
    #[Override]
    public function remove(EntityInterface $entity, ?bool $flush = null): self
    {
        $flush ??= true;

        // Remove from database
        $this->getEntityManager()
            ->remove($entity);

        if ($flush) {
            $this->getEntityManager()
                ->flush();
        }

        return $this;
    }

    #[Override]
    public function processQueryBuilder(QueryBuilder $queryBuilder): void
    {
        // Reset processed joins and callbacks
        $this->processedJoins = [
            self::INNER_JOIN => [],
            self::LEFT_JOIN => [],
        ];
        $this->processedCallbacks = [];

        $this->processJoins($queryBuilder);
        $this->processCallbacks($queryBuilder);
    }

    #[Override]
    public function addLeftJoin(array $parameters): self
    {
        if ($parameters !== []) {
            $this->addJoinToQuery(self::LEFT_JOIN, $parameters);
        }

        return $this;
    }

    #[Override]
    public function addInnerJoin(array $parameters): self
    {
        if ($parameters !== []) {
            $this->addJoinToQuery(self::INNER_JOIN, $parameters);
        }

        return $this;
    }

    #[Override]
    public function addCallback(callable $callable, ?array $args = null): self
    {
        $args ??= [];
        $hash = hash('sha256', serialize([spl_object_id((object)$callable), ...$args]));

        if (!in_array($hash, $this->processedCallbacks, true)) {
            $this->callbacks[] = [$callable, $args];
            $this->processedCallbacks[] = $hash;
        }

        return $this;
    }

    /**
     * Process defined joins for current QueryBuilder instance.
     */
    protected function processJoins(QueryBuilder $queryBuilder): void
    {
        $queuedJoins = $this->joins;
        $this->joins = [
            self::INNER_JOIN => [],
            self::LEFT_JOIN => [],
        ];

        foreach ($queuedJoins as $joinType => $joins) {
            foreach ($joins as $joinParameters) {
                $queryBuilder->{$joinType}(...$joinParameters);
            }
        }
    }

    /**
     * Process defined callbacks for current QueryBuilder instance.
     */
    protected function processCallbacks(QueryBuilder $queryBuilder): void
    {
        $callbacks = $this->callbacks;
        $this->callbacks = [];

        foreach ($callbacks as [$callback, $args]) {
            array_unshift($args, $queryBuilder);

            $callback(...$args);
        }
    }

    /**
     * Method to add defined join(s) to current QueryBuilder query. This will
     * keep track of attached join(s) so any of those are not added multiple
     * times to QueryBuilder.
     *
     * @note processJoins() method must be called for joins to actually be
     *       added to QueryBuilder. processQueryBuilder() method calls this
     *       method automatically.
     *
     * @see QueryBuilder::leftJoin()
     * @see QueryBuilder::innerJoin()
     *
     * @param string $type Join type; leftJoin, innerJoin or join
     * @param array<int, scalar> $parameters Query builder join parameters
     */
    private function addJoinToQuery(string $type, array $parameters): void
    {
        $comparison = implode('|', $parameters);

        if (!in_array($comparison, $this->processedJoins[$type], true)) {
            $this->joins[$type][] = $parameters;

            $this->processedJoins[$type][] = $comparison;
        }
    }
}
