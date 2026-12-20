<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/Methods/UpdateMethod.php
 */

namespace App\Rest\Traits\Methods;

use App\DTO\RestDtoInterface;
use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

trait UpdateMethod
{
    use WriteExistingMethod;

    /**
     * Generic 'updateMethod' method for REST resources.
     *
     * @param array<int, string>|null $allowedHttpMethods
     *
     * @throws Throwable
     */
    public function updateMethod(
        Request $request,
        RestDtoInterface $restDto,
        string $id,
        ?array $allowedHttpMethods = null,
    ): Response {
        return $this->writeExistingMethod(
            $request,
            $id,
            $allowedHttpMethods ?? [Request::METHOD_PUT],
            static fn (RestResourceInterface $resource): EntityInterface => $resource->update($id, $restDto, true),
        );
    }
}
