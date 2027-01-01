<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/RestMethodProcessCriteria.php
 */

namespace App\Rest\Traits\Methods;

use Symfony\Component\HttpFoundation\Request;

trait RestMethodProcessCriteria
{
    /**
     * @param array<string, string|array<mixed>> $criteria
     * @param string $method Name of the generic method that is running; one of Controller::METHOD_FIND,
     *                       Controller::METHOD_COUNT or Controller::METHOD_IDS
     */
    public function processCriteria(array &$criteria, Request $request, string $method): void
    {
    }
}
