<?php
declare(strict_types = 1);

namespace App\Utils;

use App\DTO\Command\OutdatedPackage;
use JsonException;
use stdClass;
use Symfony\Component\Console\Exception\RuntimeException;
use function array_is_list;
use function is_array;
use function is_string;
use function property_exists;
use function sprintf;

final class ComposerOutdatedParser
{
    /**
     * @return list<OutdatedPackage>
     *
     * @throws JsonException
     */
    public static function parse(string $output, string $path, string $key = 'installed'): array
    {
        try {
            $decoded = JSON::decode($output);
        } catch (JsonException $exception) {
            throw new JsonException(
                sprintf("Invalid Composer JSON in '%s': %s", $path, $exception->getMessage()),
                previous: $exception,
            );
        }

        return $decoded !== [] || $key === 'locked' ? self::validateResponse($decoded, $path, $key) : [];
    }

    /**
     * @return list<OutdatedPackage>
     */
    private static function validateResponse(mixed $decoded, string $path, string $key): array
    {
        /** @var mixed $packages */
        $packages = $decoded instanceof stdClass ? ($decoded->{$key} ?? null) : null;

        if (!is_array($packages) || !array_is_list($packages)) {
            throw new RuntimeException(sprintf(
                "Invalid Composer response in '%s': expected an object with a '%s' package list.",
                $path,
                $key,
            ));
        }

        $installed = [];

        foreach ($packages as $index => $package) {
            if (!$package instanceof stdClass) {
                throw new RuntimeException(sprintf(
                    "Invalid Composer response in '%s': package at index %d must be an object.",
                    $path,
                    $index,
                ));
            }

            $installed[] = self::validatePackage($package, $index, $path);
        }

        return $installed;
    }

    private static function validatePackage(stdClass $package, int $index, string $path): OutdatedPackage
    {
        return new OutdatedPackage(
            name: self::getRequiredField($package, 'name', $index, $path),
            version: self::getRequiredField($package, 'version', $index, $path),
            description: self::getOptionalField($package, 'description', $index, $path),
            latest: self::getOptionalField($package, 'latest', $index, $path),
            warning: self::getOptionalField($package, 'warning', $index, $path),
        );
    }

    private static function getRequiredField(stdClass $package, string $field, int $index, string $path): string
    {
        $value = $package->{$field} ?? null;

        if (!is_string($value) || $value === '') {
            throw new RuntimeException(sprintf(
                "Invalid Composer response in '%s': package at index %d requires a non-empty string '%s'.",
                $path,
                $index,
                $field,
            ));
        }

        return $value;
    }

    private static function getOptionalField(stdClass $package, string $field, int $index, string $path): ?string
    {
        $value = $package->{$field} ?? null;

        if (
            ($value !== null && !is_string($value))
            || ($value === null && $field !== 'description' && property_exists($package, $field))
        ) {
            throw new RuntimeException(sprintf(
                "Invalid Composer response in '%s': package at index %d has an invalid '%s' field.",
                $path,
                $index,
                $field,
            ));
        }

        return $value;
    }
}
