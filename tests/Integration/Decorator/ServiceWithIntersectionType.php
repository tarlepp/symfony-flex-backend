<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Decorator/ServiceWithIntersectionType.php
 */

namespace App\Tests\Integration\Decorator;

use Countable;
use Stringable;
use function count;

/**
 * @psalm-suppress ClassMustBeFinal
 */
class ServiceWithIntersectionType
{
    public function describe(Countable&Stringable $value): string
    {
        return (string)$value . ':' . count($value);
    }
}
