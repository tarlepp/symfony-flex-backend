<?php
declare(strict_types = 1);

/**
 * /src/Rest/ResponseHandler.php
 */

namespace App\Rest;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use Override;
use Symfony\Component\Form\FormError;
use Symfony\Component\Form\FormInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Symfony\Component\Serializer\SerializerInterface;
use Throwable;
use function array_filter;
use function array_key_exists;
use function array_map;
use function array_merge;
use function array_pop;
use function array_unique;
use function array_values;
use function end;
use function explode;
use function implode;
use function is_scalar;
use function sprintf;
use function str_starts_with;

class ResponseHandler implements ResponseHandlerInterface
{
    /**
     * Content types for supported response output formats.
     *
     * @var array<string, string>
     */
    private array $contentTypes = [
        self::FORMAT_JSON => 'application/json',
        self::FORMAT_XML => 'application/xml',
    ];

    public function __construct(
        private readonly SerializerInterface $serializer,
    ) {
    }

    #[Override]
    public function getSerializer(): SerializerInterface
    {
        return $this->serializer;
    }

    /**
     * @param RestResourceInterface<EntityInterface>|null $restResource
     *
     * @return array<string, mixed>
     *
     * @throws Throwable
     */
    #[Override]
    public function getSerializeContext(Request $request, ?RestResourceInterface $restResource = null): array
    {
        $populate = $this->getPopulate($request);
        $groups = ['default', ...$populate];

        if ($restResource !== null) {
            // Get current entity name
            $bits = explode('\\', $restResource->getEntityName());
            $entityName = end($bits);

            $populate = $this->checkPopulateAll(
                array_key_exists('populateAll', $request->query->all()),
                $populate,
                $entityName,
                $restResource,
            );

            $groups = [$entityName, ...$populate];
            $filter = static fn (string $groupName): bool => str_starts_with($groupName, 'Set.');

            if (
                array_key_exists('populateOnly', $request->query->all())
                || array_values(array_filter($groups, $filter)) !== []
            ) {
                $groups = $populate === [] ? [$entityName] : $populate;
            }
        }

        return array_merge(
            [
                'groups' => array_unique($groups),
            ],
            $restResource !== null ? $restResource->getSerializerContext() : [],
        );
    }

    /**
     * @param RestResourceInterface<EntityInterface>|null $restResource
     * @param array<string, mixed>|null $context
     *
     * @throws Throwable
     */
    #[Override]
    public function createResponse(
        Request $request,
        mixed $data,
        ?RestResourceInterface $restResource = null,
        ?int $httpStatus = null,
        ?string $format = null,
        ?array $context = null,
    ): Response {
        $httpStatus ??= 200;
        $context ??= $this->getSerializeContext($request, $restResource);
        $format = $this->getFormat($request, $format);
        $response = $this->getResponse($data, $httpStatus, $format, $context);

        // Set content type
        $response->headers->set('Content-Type', $this->contentTypes[$format]);

        return $response;
    }

    /**
     * @template T
     *
     * @param FormInterface<T> $form
     */
    #[Override]
    public function handleFormError(FormInterface $form): void
    {
        $errors = [];

        /** @var FormError $error */
        foreach ($form->getErrors(true) as $error) {
            $name = $error->getOrigin()?->getName() ?? '';

            $errors[] = sprintf(
                'Field \'%s\': %s',
                $name,
                $error->getMessage(),
            );

            if ($name === '') {
                array_pop($errors);

                $errors[] = $error->getMessage();
            }
        }

        throw new HttpException(Response::HTTP_BAD_REQUEST, implode("\n", $errors));
    }

    /**
     * Supports both `?populate=Group` and `?populate[]=Group1&populate[]=Group2` formats.
     *
     * @return list<string>
     *
     * @throws HttpException
     */
    private function getPopulate(Request $request): array
    {
        /** @psalm-suppress MixedAssignment - request values are validated below */
        $input = $request->query->all()['populate'] ?? $request->request->all()['populate'] ?? [];

        $populate = [];

        /** @psalm-suppress MixedAssignment */
        foreach ((array)$input as $value) {
            if (!is_scalar($value)) {
                throw new HttpException(Response::HTTP_BAD_REQUEST, 'Populate values must be strings.');
            }

            $populate[] = (string)$value;
        }

        return $populate;
    }

    /**
     * @param array<int, string> $populate
     * @param RestResourceInterface<EntityInterface> $restResource
     *
     * @return array<int, string>
     *
     * @throws Throwable
     */
    private function checkPopulateAll(
        bool $populateAll,
        array $populate,
        string $entityName,
        RestResourceInterface $restResource,
    ): array {
        // Set all associations to be populated
        if ($populateAll && $populate === []) {
            $associations = $restResource->getAssociations();
            $populate = array_map(
                static fn (string $assocName): string => $entityName . '.' . $assocName,
                $associations,
            );
        }

        return $populate;
    }

    /**
     * Getter method response format with fallback to default formats;
     *  - XML
     *  - JSON
     */
    private function getFormat(Request $request, ?string $format = null): string
    {
        return $format
            ?? ($request->getContentTypeFormat() === self::FORMAT_XML ? self::FORMAT_XML : self::FORMAT_JSON);
    }

    /**
     * @param array<string, mixed> $context
     */
    private function getResponse(mixed $data, int $httpStatus, string $format, array $context): Response
    {
        try {
            // Create new response
            $response = new Response();
            $response->setContent($this->serializer->serialize($data, $format, $context));
            $response->setStatusCode($httpStatus);
        } catch (Throwable $exception) {
            $status = Response::HTTP_BAD_REQUEST;

            throw new HttpException($status, $exception->getMessage(), $exception, [], $status);
        }

        return $response;
    }
}
