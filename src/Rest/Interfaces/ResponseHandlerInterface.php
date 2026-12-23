<?php
declare(strict_types = 1);

/**
 * /src/Rest/Interfaces/ResponseHandlerInterface.php
 */

namespace App\Rest\Interfaces;

use App\Entity\Interfaces\EntityInterface;
use Symfony\Component\Form\FormInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Symfony\Component\Serializer\SerializerInterface;

interface ResponseHandlerInterface
{
    /**
     * Constants for response output formats.
     */
    // @codeCoverageIgnoreStart
    public const string FORMAT_JSON = 'json';
    public const string FORMAT_XML = 'xml';
    // @codeCoverageIgnoreEnd

    public function __construct(SerializerInterface $serializer);

    /**
     * Getter for serializer
     */
    public function getSerializer(): SerializerInterface;

    /**
     * Helper method to get serialization context for request.
     *
     * @param RestResourceInterface<EntityInterface>|null $restResource
     *
     * @return array<string, mixed>
     */
    public function getSerializeContext(Request $request, ?RestResourceInterface $restResource = null): array;

    /**
     * Helper method to create response for request.
     *
     * @codeCoverageIgnore This is needed because variables are multiline
     *
     * @param RestResourceInterface<EntityInterface>|null $restResource
     * @param array<string, mixed>|null $context
     *
     * @throws HttpException
     */
    public function createResponse(
        Request $request,
        mixed $data,
        ?RestResourceInterface $restResource = null,
        ?int $httpStatus = null,
        ?string $format = null,
        ?array $context = null,
    ): Response;

    /**
     * Method to handle form errors.
     *
     * @template T
     *
     * @param FormInterface<T> $form
     *
     * @throws HttpException
     */
    public function handleFormError(FormInterface $form): void;
}
