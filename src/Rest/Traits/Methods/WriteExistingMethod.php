<?php
declare(strict_types = 1);

namespace App\Rest\Traits\Methods;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

trait WriteExistingMethod
{
    /**
     * @param array<int, string> $allowedHttpMethods
     * @param callable(RestResourceInterface<EntityInterface>): EntityInterface $write
     *
     * @throws Throwable
     */
    private function writeExistingMethod(
        Request $request,
        string $id,
        array $allowedHttpMethods,
        callable $write,
    ): Response {
        $resource = $this->getResourceForMethod($request, $allowedHttpMethods);

        try {
            $data = $write($resource);

            return $this->getResponseHandler()
                ->createResponse($request, $data, $resource);
        } catch (Throwable $exception) {
            throw $this->handleRestMethodException($exception, $id);
        }
    }
}
