<?php
declare(strict_types = 1);

/**
 * /src/Rest/Interfaces/ControllerInterface.php
 */

namespace App\Rest\Interfaces;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\ResponseHandler;
use LogicException;
use Symfony\Component\DependencyInjection\Attribute\AutoconfigureTag;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpKernel\Exception\MethodNotAllowedHttpException;
use Throwable;
use UnexpectedValueException;

#[AutoconfigureTag('app.rest.controller')]
interface ControllerInterface
{
    /**
     * Getter method for `resource` service.
     *
     * @return RestResourceInterface<EntityInterface>
     *
     * @throws UnexpectedValueException
     */
    public function getResource(): RestResourceInterface;

    /**
     * Getter method for `ResponseHandler` service.
     *
     * @throws UnexpectedValueException
     */
    public function getResponseHandler(): ResponseHandlerInterface;

    /**
     * Setter method for `ResponseHandler` service, this is called by Symfony
     * DI.
     */
    public function setResponseHandler(ResponseHandler $responseHandler): static;

    /**
     * Getter method for used DTO class for current controller.
     *
     * @throws UnexpectedValueException
     */
    public function getDtoClass(?string $method = null): string;

    /**
     * Method to validate REST trait method.
     *
     * @param array<int, string> $allowedHttpMethods
     *
     * @throws LogicException
     * @throws MethodNotAllowedHttpException
     */
    public function validateRestMethod(Request $request, array $allowedHttpMethods): void;

    /**
     * Method to handle possible REST method trait exception.
     */
    public function handleRestMethodException(Throwable $exception, ?string $id = null): Throwable;

    /**
     * @param array<int, string> $allowedHttpMethods
     *
     * @return RestResourceInterface<EntityInterface>
     */
    public function getResourceForMethod(Request $request, array $allowedHttpMethods): RestResourceInterface;

    /**
     * Method to process current criteria array.
     *
     * @param array<string, string|array<mixed>> $criteria
     * @param string $method Name of the generic method that is running; one of Controller::METHOD_FIND,
     *                       Controller::METHOD_COUNT or Controller::METHOD_IDS
     */
    public function processCriteria(array &$criteria, Request $request, string $method): void;
}
