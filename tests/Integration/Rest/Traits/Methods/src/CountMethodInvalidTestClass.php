<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Rest/Traits/Methods/CountMethodInvalidTestClass.php
 */

namespace App\Tests\Integration\Rest\Traits\Methods\src;

use App\Entity\Interfaces\EntityInterface;
use App\Rest\Interfaces\ResponseHandlerInterface;
use App\Rest\Interfaces\RestResourceInterface;
use App\Rest\Traits\Actions\RestActionBase;
use App\Rest\Traits\Methods\CountMethod;
use App\Rest\Traits\RestMethodHelper;
use BadMethodCallException;

/**
 * Class CountMethodInvalidTestClass - just a dummy class so that we can actually test that trait.
 */
final class CountMethodInvalidTestClass
{
    use CountMethod;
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
