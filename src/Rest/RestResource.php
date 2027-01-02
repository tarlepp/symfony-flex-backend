<?php
declare(strict_types = 1);

/**
 * /src/Rest/RestResource.php
 */

namespace App\Rest;

use App\DTO\RestDtoInterface;
use App\Entity\Interfaces\EntityInterface;
use App\Repository\Interfaces\BaseRepositoryInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Override;
use Symfony\Component\Validator\Validator\ValidatorInterface;
use Symfony\Contracts\Service\Attribute\Required;
use UnexpectedValueException;
use function array_keys;
use function min;
use function sprintf;

/**
 * @template TEntity of EntityInterface
 * @implements RestResourceInterface<TEntity>
 */
abstract class RestResource implements RestResourceInterface
{
    /** @use Traits\RestResourceBaseMethods<TEntity> */
    use Traits\RestResourceBaseMethods;

    /**
     * Limit for REST API list requests without a `limit` parameter. Does not affect `find` calls from PHP code.
     */
    protected int $defaultLimit = 1000;

    /**
     * Biggest `limit` that a REST API list request can use. Does not affect `find` calls from PHP code.
     */
    protected int $maxLimit = 1000;

    private ValidatorInterface $validator;
    private string $dtoClass = '';

    /**
     * @param BaseRepositoryInterface<TEntity> $repository
     */
    public function __construct(
        protected readonly BaseRepositoryInterface $repository,
    ) {
    }

    #[Override]
    public function getSerializerContext(): array
    {
        return [];
    }

    #[Override]
    public function getDefaultLimit(): int
    {
        return min($this->defaultLimit, $this->getMaxLimit());
    }

    #[Override]
    public function getMaxLimit(): int
    {
        return $this->maxLimit;
    }

    /**
     * @return BaseRepositoryInterface<TEntity>
     */
    #[Override]
    public function getRepository(): BaseRepositoryInterface
    {
        return $this->repository;
    }

    #[Override]
    public function getValidator(): ValidatorInterface
    {
        return $this->validator;
    }

    /**
     * @return self<TEntity>
     */
    #[Required]
    #[Override]
    public function setValidator(
        ValidatorInterface $validator,
    ): self {
        $this->validator = $validator;

        return $this;
    }

    #[Override]
    public function getDtoClass(): string
    {
        if ($this->dtoClass === '') {
            $message = sprintf(
                'DTO class not specified for \'%s\' resource',
                static::class,
            );

            throw new UnexpectedValueException($message);
        }

        return $this->dtoClass;
    }

    /**
     * @return RestResourceInterface<TEntity>
     */
    #[Override]
    public function setDtoClass(string $dtoClass): RestResourceInterface
    {
        $this->dtoClass = $dtoClass;

        return $this;
    }

    #[Override]
    public function getEntityName(): string
    {
        return $this->getRepository()
            ->getEntityName();
    }

    #[Override]
    public function getReference(string $id): ?object
    {
        return $this->getRepository()
            ->getReference($id);
    }

    #[Override]
    public function getAssociations(): array
    {
        return array_keys($this->getRepository()->getAssociations());
    }

    #[Override]
    public function getDtoForEntity(
        string $id,
        string $dtoClass,
        RestDtoInterface $dto,
        ?bool $patch = null,
    ): RestDtoInterface {
        $patch ??= false;

        // Fetch entity
        $entity = $this->getEntity($id);

        /**
         * Create new instance of DTO and load entity to that.
         *
         * @var RestDtoInterface $restDto
         * @var class-string<RestDtoInterface> $dtoClass
         */
        $restDto = new $dtoClass()
            ->setId($id);

        if ($patch === true) {
            $restDto->load($entity);
        }

        $restDto->patch($dto);

        return $restDto;
    }
}
