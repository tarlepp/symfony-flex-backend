<?php
declare(strict_types = 1);

/**
 * /src/Resource/LogLoginFailureResource.php
 */

namespace App\Resource;

use App\DTO\RestDtoInterface;
use App\Entity\Interfaces\EntityInterface;
use App\Entity\LogLoginFailure as Entity;
use App\Entity\User;
use App\Repository\LogLoginFailureRepository as Repository;
use App\Rest\RestResource;
use DateTimeImmutable;
use Throwable;

/**
 * @extends RestResource<Entity>
 * @codingStandardsIgnoreStart
 *
 * @method Entity getReference(string $id)
 * @method Repository getRepository()
 * @method array<int, Entity> find(?array $criteria = null, ?array $orderBy = null, ?int $limit = null, ?int $offset = null, ?array $search = null)
 * @method Entity|null findOne(string $id, ?bool $throwExceptionIfNotFound = null)
 * @method Entity|null findOneBy(array $criteria, ?array $orderBy = null, ?bool $throwExceptionIfNotFound = null)
 * @method Entity create(RestDtoInterface $dto, ?bool $flush = null, ?bool $skipValidation = null)
 * @method Entity update(string $id, RestDtoInterface $dto, ?bool $flush = null, ?bool $skipValidation = null)
 * @method Entity patch(string $id, RestDtoInterface $dto, ?bool $flush = null, ?bool $skipValidation = null)
 * @method Entity delete(string $id, ?bool $flush = null)
 * @method Entity save(EntityInterface $entity, ?bool $flush = null, ?bool $skipValidation = null)
 *
 * @codingStandardsIgnoreEnd
 */
class LogLoginFailureResource extends RestResource
{
    public function __construct(
        Repository $repository,
    ) {
        parent::__construct($repository);
    }

    /**
     * Method to reset specified user log login failures.
     *
     * @throws Throwable
     */
    public function reset(User $user): void
    {
        $this->getRepository()
            ->clear($user);
    }

    /**
     * Method to count login failures of specified user after specified time, which must be in UTC.
     *
     * @throws Throwable
     */
    public function countSince(string $userId, DateTimeImmutable $since): int
    {
        return $this->getRepository()
            ->countSince($userId, $since);
    }
}
