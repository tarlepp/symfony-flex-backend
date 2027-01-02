<?php
declare(strict_types = 1);

/**
 * /src/Security/Handler/TranslatedAuthenticationFailureHandler.php
 */

namespace App\Security\Handler;

use Lexik\Bundle\JWTAuthenticationBundle\Event\AuthenticationFailureEvent;
use Lexik\Bundle\JWTAuthenticationBundle\Response\JWTAuthenticationFailureResponse;
use Lexik\Bundle\JWTAuthenticationBundle\Security\Http\Authentication\AuthenticationFailureHandler;
use Override;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Security\Core\Exception\AuthenticationException;
use Symfony\Component\Security\Core\Exception\TooManyLoginAttemptsAuthenticationException;
use Symfony\Contracts\EventDispatcher\EventDispatcherInterface;
use Symfony\Contracts\Translation\TranslatorInterface;
use function max;

class TranslatedAuthenticationFailureHandler extends AuthenticationFailureHandler
{
    public function __construct(
        EventDispatcherInterface $dispatcher,
        private readonly TranslatorInterface $translator,
    ) {
        parent::__construct($dispatcher);
    }

    /**
     * {@inheritDoc}
     *
     * @see https://github.com/lexik/LexikJWTAuthenticationBundle/issues/944
     *
     * @noinspection PhpMissingParentCallCommonInspection
     */
    #[Override]
    public function onAuthenticationFailure(Request $request, AuthenticationException $exception): Response
    {
        $response = $exception instanceof TooManyLoginAttemptsAuthenticationException
            ? $this->getTooManyLoginAttemptsResponse($exception)
            : new JWTAuthenticationFailureResponse($this->translator->trans('Invalid credentials.', [], 'security'));

        $event = new AuthenticationFailureEvent($exception, $response);

        $this->dispatcher->dispatch($event);

        return $event->getResponse() ?? new JWTAuthenticationFailureResponse();
    }

    private function getTooManyLoginAttemptsResponse(
        TooManyLoginAttemptsAuthenticationException $exception,
    ): JWTAuthenticationFailureResponse {
        $messageData = $exception->getMessageData();

        $response = new JWTAuthenticationFailureResponse(
            $this->translator->trans($exception->getMessageKey(), $messageData, 'security'),
            Response::HTTP_TOO_MANY_REQUESTS,
        );

        // Exception contains only full minutes, and those can be missing or zero
        $response->headers->set('Retry-After', (string)(max(1, (int)$messageData['%minutes%']) * 60));

        return $response;
    }
}
