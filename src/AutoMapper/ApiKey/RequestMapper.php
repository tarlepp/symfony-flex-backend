<?php
declare(strict_types = 1);

/**
 * /src/AutoMapper/ApiKey/RequestMapper.php
 */

namespace App\AutoMapper\ApiKey;

use App\AutoMapper\RestRequestMapper;
use App\Entity\UserGroup;
use App\Resource\UserGroupResource;
use App\Utils\DateTimeParser;
use DateTimeImmutable;
use Override;
use Symfony\Component\HttpKernel\Exception\BadRequestHttpException;
use Throwable;
use function array_map;
use function is_string;
use const DATE_ATOM;
use const DATE_RFC3339_EXTENDED;

class RequestMapper extends RestRequestMapper
{
    /**
     * Properties to map to destination object.
     *
     * @var array<int, non-empty-string>
     */
    #[Override]
    protected static array $properties = [
        'description',
        'expiresAt',
        'userGroups',
    ];

    public function __construct(
        private readonly UserGroupResource $userGroupResource,
    ) {
    }

    protected function transformExpiresAt(mixed $expiresAt): ?DateTimeImmutable
    {
        if ($expiresAt === null) {
            return null;
        }

        $output = is_string($expiresAt)
            ? DateTimeParser::parse($expiresAt, DATE_ATOM, DATE_RFC3339_EXTENDED)
            : null;

        return $output ?? throw new BadRequestHttpException(
            'Invalid `expiresAt` value, expected format is `2030-12-31T23:59:59+00:00`',
        );
    }

    /**
     * @param array<int, string> $userGroups
     *
     * @return array<int, UserGroup>
     *
     * @throws Throwable
     */
    protected function transformUserGroups(array $userGroups): array
    {
        return array_map(
            fn (string $userGroupUuid): UserGroup => $this->userGroupResource->getReference($userGroupUuid),
            $userGroups,
        );
    }
}
