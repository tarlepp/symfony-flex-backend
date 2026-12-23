<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/FindOneMethodTestClass.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods\src;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Controller;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Methods\FindOneMethod;

/**
 * Class FindOneMethodTestClass - just a dummy class so that we can actually test that trait.
 */
final class FindOneMethodTestClass extends Controller
{
    use FindOneMethod;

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
