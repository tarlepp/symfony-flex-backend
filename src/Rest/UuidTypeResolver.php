<?php
declare(strict_types = 1);

/**
 * /src/Rest/UuidTypeResolver.php
 */

namespace App\Rest;

use Psr\Log\LoggerInterface;
use Ramsey\Uuid\Doctrine\UuidBinaryOrderedTimeType;
use Ramsey\Uuid\Doctrine\UuidBinaryType;
use Ramsey\Uuid\Exception\InvalidUuidStringException;
use Ramsey\Uuid\Rfc4122\FieldsInterface;

final class UuidTypeResolver
{
    public function __construct(
        private readonly LoggerInterface $logger,
    ) {
    }

    public function getType(string $value): ?string
    {
        try {
            $fields = UuidHelper::getFactory()->fromString($value)->getFields();

            if ($fields instanceof FieldsInterface) {
                return $fields->getVersion() === 1 ? UuidBinaryOrderedTimeType::NAME : UuidBinaryType::NAME;
            }
        } catch (InvalidUuidStringException $exception) {
            $this->logger->info($exception->getMessage());
        }

        return null;
    }
}
