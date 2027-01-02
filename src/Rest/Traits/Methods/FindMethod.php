<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/Methods/FindMethod.php
 */

namespace App\Rest\Traits\Methods;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Controller;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\RequestHandler;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Throwable;
use function sprintf;

trait FindMethod
{
    /**
     * Generic 'findMethod' method for REST resources.
     *
     * @param array<int, string>|null $allowedHttpMethods
     *
     * @throws Throwable
     */
    public function findMethod(Request $request, ?array $allowedHttpMethods = null): Response
    {
        $resource = $this->getResourceForMethod($request, $allowedHttpMethods ?? [Request::METHOD_GET]);

        // Determine used parameters
        $orderBy = RequestHandler::getOrderBy($request);
        $limit = $this->getLimitForFindMethod($request, $resource);
        $offset = RequestHandler::getOffset($request);
        $search = RequestHandler::getSearchTerms($request);

        try {
            // Count first, because joins and callbacks that are added for the list apply to the next query
            $totalCount = $this->getTotalCountForFindMethod($request, $resource, $search);

            $criteria = RequestHandler::getCriteria($request);

            $this->processCriteria($criteria, $request, __METHOD__);

            $entities = $resource->find($criteria, $orderBy, $limit, $offset, $search);

            $response = $this
                ->getResponseHandler()
                ->createResponse($request, $entities, $resource);

            $response->headers->add([
                'X-Total-Count' => (string)$totalCount,
                'X-Limit' => (string)$limit,
                'X-Max-Limit' => (string)$resource->getMaxLimit(),
                'X-Offset' => (string)($offset ?? 0),
            ]);

            return $response;
        } catch (Throwable $exception) {
            throw $this->handleRestMethodException($exception);
        }
    }

    /**
     * Method to get limit from the request or from the resource, and to check that it is not over the maximum.
     *
     * @param RestResourceInterface<EntityInterface> $resource
     *
     * @throws HttpException
     */
    private function getLimitForFindMethod(Request $request, RestResourceInterface $resource): int
    {
        $limit = RequestHandler::getLimit($request) ?? $resource->getDefaultLimit();

        if ($limit > $resource->getMaxLimit()) {
            throw new HttpException(
                Response::HTTP_BAD_REQUEST,
                sprintf('Current \'limit\' parameter is too big, maximum is %d.', $resource->getMaxLimit()),
                code: Response::HTTP_BAD_REQUEST,
            );
        }

        return $limit;
    }

    /**
     * Method to count all the matching items, this gives the same result as `countMethod` does.
     *
     * @param RestResourceInterface<EntityInterface> $resource
     * @param array<string, array<int, string>> $search
     *
     * @throws Throwable
     */
    private function getTotalCountForFindMethod(Request $request, RestResourceInterface $resource, array $search): int
    {
        $criteria = RequestHandler::getCriteria($request);

        $this->processCriteria($criteria, $request, CountMethod::class . '::' . Controller::METHOD_COUNT);

        return $resource->count($criteria, $search);
    }
}
