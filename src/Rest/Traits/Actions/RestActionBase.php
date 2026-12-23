<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/Actions/RestActionBase.php
 */

namespace App\Rest\Traits\Actions;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Symfony\Component\HttpFoundation\Request;

trait RestActionBase
{
    /**
     * @param array<int, string> $allowedHttpMethods
     *
     * @return RestResourceInterface<EntityInterface>
     */
    public function getResourceForMethod(Request $request, array $allowedHttpMethods): RestResourceInterface
    {
        // Make sure that we have everything we need to make this work
        $this->validateRestMethod($request, $allowedHttpMethods);

        // Get current resource service
        return $this->getResource();
    }
}
