<?php
declare(strict_types = 1);

/**
 * /src/Form/DataTransformer/ExpiresAtTransformer.php
 */

namespace App\Form\DataTransformer;

use App\Utils\DateTimeParser;
use DateTimeImmutable;
use DateTimeZone;
use Override;
use Symfony\Component\Form\DataTransformerInterface;
use Symfony\Component\Form\Exception\TransformationFailedException;
use function sprintf;

/**
 * @implements DataTransformerInterface<DateTimeImmutable|string|null, string|null>
 */
class ExpiresAtTransformer implements DataTransformerInterface
{
    private const string NEVER = 'never';
    private const string FORMAT = 'Y-m-d H:i:s';
    private const string FORMAT_WITHOUT_SECONDS = 'Y-m-d H:i';

    /**
     * {@inheritDoc}
     *
     * Transforms date and time object to UTC text. Invalid command option value is passed here as a text, that is
     * returned as is so that user gets an error of it.
     */
    #[Override]
    public function transform(mixed $value): string
    {
        if ($value instanceof DateTimeImmutable) {
            return $value->setTimezone(new DateTimeZone('UTC'))
                ->format(self::FORMAT);
        }

        return $value ?? self::NEVER;
    }

    /**
     * {@inheritDoc}
     *
     * Transforms UTC text to date and time object.
     */
    #[Override]
    public function reverseTransform(mixed $value): ?DateTimeImmutable
    {
        $value = (string)$value;

        if ($value === '' || $value === self::NEVER) {
            return null;
        }

        return DateTimeParser::parse($value, self::FORMAT, self::FORMAT_WITHOUT_SECONDS)
            ?? throw new TransformationFailedException(
                sprintf('Invalid date and time "%s", use "YYYY-MM-DD HH:MM" or "%s"', $value, self::NEVER),
            );
    }
}
