<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/CreateMethodInvalidTestClass.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods\src;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Actions\RestActionBase;
use App\Rest\Traits\Methods\CreateMethod;
use App\Rest\Traits\RestMethodHelper;
use BadMethodCallException;

/**
 * Class CreateMethodInvalidTestClass - just a dummy class so that we can actually test that trait.
 */
final class CreateMethodInvalidTestClass
{
    use CreateMethod;
    use RestActionBase;
    use RestMethodHelper;

    /**
     * @return RestResourceInterface<EntityInterface>
     */
    public function getResource(): RestResourceInterface
    {
        throw new BadMethodCallException('This method should not be called.');
    }

    public function getResponseHandler(): ResponseHandlerInterface
    {
        throw new BadMethodCallException('This method should not be called.');
    }
}
