<?php
declare(strict_types = 1);

/**
 * /src/Rest/Traits/Methods/PatchMethod.php
 */

namespace App\Rest\Traits\Methods;

use App\DTO\RestDtoInterface;
use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

trait PatchMethod
{
    use WriteExistingMethod;

    /**
     * Generic 'patchMethod' method for REST resources.
     *
     * @param array<int, string>|null $allowedHttpMethods
     *
     * @throws Throwable
     */
    public function patchMethod(
        Request $request,
        RestDtoInterface $restDto,
        string $id,
        ?array $allowedHttpMethods = null,
    ): Response {
        return $this->writeExistingMethod(
            $request,
            $id,
            $allowedHttpMethods ?? [Request::METHOD_PATCH],
            static fn (RestResourceInterface $resource): EntityInterface => $resource->patch($id, $restDto, true),
        );
    }
}
