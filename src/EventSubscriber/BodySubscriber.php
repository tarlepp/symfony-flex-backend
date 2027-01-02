<?php
declare(strict_types = 1);

/**
 * /src/EventSubscriber/BodySubscriber.php
 */

namespace App\EventSubscriber;

use App\Utils\JSON;
use JsonException;
use Override;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Event\RequestEvent;
use Symfony\Component\HttpKernel\Exception\HttpException;
use function in_array;
use function is_array;

class BodySubscriber implements EventSubscriberInterface
{
    /**
     * {@inheritDoc}
     */
    #[Override]
    public static function getSubscribedEvents(): array
    {
        return [
            RequestEvent::class => [
                'onKernelRequest',
                10,
            ],
        ];
    }

    /**
     * Implementation of BodySubscriber event. Purpose of this is to convert JSON request data to proper request
     * parameters.
     *
     * @throws HttpException
     */
    public function onKernelRequest(RequestEvent $event): void
    {
        // Get current request
        $request = $event->getRequest();

        // If request has some content and is JSON type convert it to request parameters
        if ($request->getContent() !== '' && $this->isJsonRequest($request)) {
            $this->transformJsonBody($request);
        }
    }

    /**
     * Method to determine if current Request is JSON type or not.
     */
    private function isJsonRequest(Request $request): bool
    {
        return in_array($request->getContentTypeFormat(), [null, 'json', 'txt'], true);
    }

    /**
     * Method to transform JSON type request to proper request parameters.
     *
     * @throws HttpException
     */
    private function transformJsonBody(Request $request): void
    {
        try {
            /** @var mixed $data */
            $data = JSON::decode($request->getContent(), true);
        } catch (JsonException $exception) {
            throw new HttpException(
                Response::HTTP_BAD_REQUEST,
                'Request body is not valid JSON.',
                $exception,
            );
        }

        if (is_array($data)) {
            /** @var array<string, mixed> $data */
            $request->request->replace($data);
        }
    }
}
