<?php
declare(strict_types = 1);

namespace App\Tests\Integration\Rest\Traits\Methods\src;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Controller;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Methods\PatchMethod;
use App\Rest\Traits\Methods\UpdateMethod;

final class UpdateAndPatchMethodTestClass extends Controller
{
    use PatchMethod;
    use UpdateMethod;

    /**
     * @param RestResourceInterface<EntityInterface> $resource
     */
    public function __construct(
        RestResourceInterface $resource,
        ResponseHandlerInterface $responseHandler,
    ) {
        parent::__construct($resource);

        $this->responseHandler = $responseHandler;
    }
}
