<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/RestMethodProcessCriteria.php
 */

namespace App\Rest\Traits\Methods;

use Symfony\Component\HttpFoundation\Request;
use function str_ends_with;

trait RestMethodProcessCriteria
{
    /**
     * @param array<string, string|array<mixed>> $criteria
     * @param string $method Full name of the generic method that is running, for example
     *                       App\Rest\Traits\Methods\FindMethod::findMethod
     *
     * @see self::isRestMethod() to check which method is running
     */
    public function processCriteria(array &$criteria, Request $request, string $method): void
    {
    }

    /**
     * Method to check if given `processCriteria` method name is the given Controller::METHOD_* method.
     */
    protected function isRestMethod(string $method, string $restMethod): bool
    {
        return str_ends_with($method, '::' . $restMethod);
    }
}
