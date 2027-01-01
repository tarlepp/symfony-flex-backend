<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/src/ProcessCriteriaTestClass.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods\src;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Controller;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Methods\CountMethod;
use App\Rest\Traits\Methods\FindMethod;
use App\Rest\Traits\Methods\IdsMethod;
use Override;
use Symfony\Component\HttpFoundation\Request;

/**
 * Class ProcessCriteriaTestClass - records the method names that `processCriteria` receives.
 */
final class ProcessCriteriaTestClass extends Controller
{
    use CountMethod;
    use FindMethod;
    use IdsMethod;

    /**
     * @var list<string>
     */
    public array $methods = [];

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

    #[Override]
    public function processCriteria(array &$criteria, Request $request, string $method): void
    {
        $this->methods[] = $method;
    }
}
