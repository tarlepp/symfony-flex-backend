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
use App\Rest\Traits\Methods\FindOneMethod;
use App\Rest\Traits\Methods\IdsMethod;
use Override;
use Symfony\Component\HttpFoundation\Request;
use function array_filter;
use function array_values;

/**
 * Class ProcessCriteriaTestClass - records what `processCriteria` receives and how it matches the method names.
 */
final class ProcessCriteriaTestClass extends Controller
{
    use CountMethod;
    use FindMethod;
    use FindOneMethod;
    use IdsMethod;

    /**
     * @var list<string>
     */
    public array $methods = [];

    /**
     * @var list<list<string>>
     */
    public array $matches = [];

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
        $this->matches[] = array_values(
            array_filter(
                [self::METHOD_FIND, self::METHOD_COUNT, self::METHOD_IDS],
                fn (string $restMethod): bool => $this->isRestMethod($method, $restMethod),
            ),
        );
    }
}
