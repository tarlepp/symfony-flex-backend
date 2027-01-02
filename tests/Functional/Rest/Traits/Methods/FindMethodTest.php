<?php
declare(strict_types = 1);

/**
 * /tests/Functional/Rest/Traits/Methods/FindMethodTest.php
 */

namespace App\Tests\Functional\Rest\Traits\Methods;

use App\Resource\UserResource;
use App\Rest\Controller;
use App\Rest\ResponseHandler;
use App\Rest\Traits\Methods\FindMethod;
use App\Utils\JSON;
use Doctrine\ORM\QueryBuilder;
use Override;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\HttpFoundation\Request;
use Throwable;
use function array_column;

final class FindMethodTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Test that joins and selects of the list do not affect to the total count')]
    public function testThatListCustomizationsAreNotUsedInTotalCount(): void
    {
        $resource = self::getContainer()->get(UserResource::class);

        $controller = new class($resource) extends Controller {
            use FindMethod;

            /**
             * @var list<string>
             */
            public array $queries = [];

            #[Override]
            public function processCriteria(array &$criteria, Request $request, string $method): void
            {
                if (!$this->isRestMethod($method, self::METHOD_FIND)) {
                    return;
                }

                $this->getResource()
                    ->getRepository()
                    ->addLeftJoin(['entity.userGroups', 'userGroups'])
                    ->addLeftJoin(['userGroups.role', 'role'])
                    ->addCallback(function (QueryBuilder $queryBuilder): void {
                        $queryBuilder->addSelect('userGroups', 'role');

                        $this->queries[] = $queryBuilder->getDQL();
                    });
            }
        };
        $controller->setResponseHandler(self::getContainer()->get(ResponseHandler::class));

        $response = $controller->findMethod(
            Request::create('/?order=-username&limit=2&populate[]=User&populate[]=User.userGroups'),
        );

        /** @var array<int, array{username: string, userGroups: array<int, mixed>}> $users */
        $users = JSON::decode((string)$response->getContent(), true);

        self::assertSame('6', $response->headers->get('X-Total-Count'));
        self::assertSame(['john-user', 'john-root'], array_column($users, 'username'));
        self::assertCount(1, $users[0]['userGroups']);

        // Customizations are used only once, and that is in the list query
        self::assertCount(1, $controller->queries);
        self::assertStringStartsWith('SELECT entity, userGroups, role FROM', $controller->queries[0]);
    }
}
