<?php
declare(strict_types = 1);

/**
 * /src/DTO/ApiKey/ApiKey.php
 */

namespace App\DTO\ApiKey;

use App\DTO\RestDto;
use App\Entity\ApiKey as Entity;
use App\Entity\Interfaces\EntityInterface;
use App\Entity\Interfaces\UserGroupAwareInterface;
use App\Entity\UserGroup as UserGroupEntity;
use App\Validator\Constraints as AppAssert;
use DateTimeImmutable;
use Override;
use Symfony\Component\Validator\Constraints as Assert;
use function array_map;

/**
 * @method Entity|EntityInterface update(EntityInterface $entity)
 */
class ApiKey extends RestDto
{
    /**
     * @var array<string, string>
     */
    #[Override]
    protected static array $mappings = [
        'userGroups' => 'updateUserGroups',
    ];

    #[Assert\NotBlank]
    #[Assert\NotNull]
    protected string $description = '';

    protected ?DateTimeImmutable $expiresAt = null;

    /**
     * @var UserGroupEntity[]|array<int, UserGroupEntity>
     */
    #[AppAssert\EntityReferenceExists(UserGroupEntity::class)]
    protected array $userGroups = [];

    public function getDescription(): ?string
    {
        return $this->description;
    }

    public function setDescription(string $description): self
    {
        $this->setVisited('description');

        $this->description = $description;

        return $this;
    }

    public function getExpiresAt(): ?DateTimeImmutable
    {
        return $this->expiresAt;
    }

    public function setExpiresAt(?DateTimeImmutable $expiresAt): self
    {
        $this->setVisited('expiresAt');

        $this->expiresAt = $expiresAt;

        return $this;
    }

    /**
     * @return array<array-key, UserGroupEntity>
     */
    public function getUserGroups(): array
    {
        return $this->userGroups;
    }

    /**
     * @param array<int, UserGroupEntity> $userGroups
     */
    public function setUserGroups(array $userGroups): self
    {
        $this->setVisited('userGroups');

        $this->userGroups = $userGroups;

        return $this;
    }

    /**
     * {@inheritDoc}
     *
     * @param EntityInterface|Entity $entity
     */
    #[Override]
    public function load(EntityInterface $entity): self
    {
        if ($entity instanceof Entity) {
            $this->id = $entity->getId();
            $this->description = $entity->getDescription();
            $this->expiresAt = $entity->getExpiresAt();

            $groups = $entity->getUserGroups()
                ->toArray();

            $this->userGroups = $groups;
        }

        return $this;
    }

    /**
     * Method to update ApiKey entity user groups.
     *
     * @param array<int, UserGroupEntity> $value
     */
    protected function updateUserGroups(UserGroupAwareInterface $entity, array $value): self
    {
        $entity->clearUserGroups();

        array_map(
            static fn (UserGroupEntity $userGroup): UserGroupAwareInterface => $entity->addUserGroup($userGroup),
            $value,
        );

        return $this;
    }
}
