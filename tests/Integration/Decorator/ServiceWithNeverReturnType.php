<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Decorator/ServiceWithNeverReturnType.php
 */

namespace App\Tests\Integration\Decorator;

use RuntimeException;

/**
 * Helper class for testing StopwatchDecorator with `never`-returning methods.
 *
 * A `never` return type means the method will always throw an exception or call exit/die.
 * The proxy generator must treat `never` like `void` (no `return` statement in the proxy body),
 * otherwise PHP would raise a fatal error when compiling the generated proxy class.
 *
 * @psalm-suppress ClassMustBeFinal
 */
class ServiceWithNeverReturnType
{
    public function __construct(
        public readonly ?RuntimeException $failure = null,
    ) {
    }

    public function mayThrow(bool $fail): string
    {
        if ($fail) {
            throw $this->failure ?? new RuntimeException('Expected failure');
        }

        return 'ok';
    }

    public function mayThrowVoid(bool $fail): void
    {
        if ($fail) {
            throw $this->failure ?? new RuntimeException('Expected failure');
        }
    }

    public function preservesParameterNames(
        string $failure,
        string $returnValue,
        string $__stopwatchFailure,
        string $__stopwatchReturnValue,
    ): string {
        return $failure . $returnValue . $__stopwatchFailure . $__stopwatchReturnValue;
    }

    public function preservesReference(?string &$__stopwatchFailure, string $__stopwatchFailure_): void
    {
        $__stopwatchFailure = (string)$__stopwatchFailure . $__stopwatchFailure_;
    }

    public function alwaysThrows(): never
    {
        throw new RuntimeException('This method never returns normally');
    }
}
