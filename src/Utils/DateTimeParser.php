<?php
declare(strict_types = 1);

/**
 * /src/Utils/DateTimeParser.php
 */

namespace App\Utils;

use DateTimeImmutable;
use DateTimeZone;

class DateTimeParser
{
    /**
     * Method to parse date and time as UTC, if value matches exactly to one of the specified formats. Value is expected
     * to be in UTC when the format does not contain time zone.
     */
    public static function parse(string $value, string ...$formats): ?DateTimeImmutable
    {
        $utc = new DateTimeZone('UTC');

        foreach ($formats as $format) {
            $dateTime = DateTimeImmutable::createFromFormat($format, $value, $utc);

            // Last errors contains also warnings, eg. from dates that do not exist like 31st of February
            if ($dateTime !== false && DateTimeImmutable::getLastErrors() === false) {
                $dateTime = $dateTime->setTimezone($utc);

                return self::isSupportedByDatabase($dateTime) ? $dateTime : null;
            }
        }

        return null;
    }

    /**
     * MariaDB `DATETIME` supports years from 1000 to 9999.
     */
    private static function isSupportedByDatabase(DateTimeImmutable $dateTime): bool
    {
        $year = (int)$dateTime->format('Y');

        return $year >= 1000 && $year <= 9999;
    }
}
