<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Controller/v1/UserGroup/UserGroupControllerTest.php
 */

namespace App\Tests\Integration\Controller\v1\UserGroup;

use App\Controller\v1\UserGroup\UserGroupController;
use App\Resource\UserGroupResource;
use App\Tests\Integration\TestCase\RestIntegrationControllerTestCase;
use Override;

/**
 * @method \App\Controller\v1\UserGroup\UserGroupController getController()
 */
final class UserGroupControllerTest extends RestIntegrationControllerTestCase
{
    /**
     * @var class-string
     */
    #[Override]
    protected string $controllerClass = UserGroupController::class;

    /**
     * @var class-string
     */
    #[Override]
    protected string $resourceClass = UserGroupResource::class;
}
