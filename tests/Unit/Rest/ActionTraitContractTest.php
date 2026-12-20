<?php
declare(strict_types = 1);

namespace App\Tests\Unit\Rest;

use App\DTO\RestDtoInterface;
use App\Enum\Role;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\TestCase;
use ReflectionAttribute;
use ReflectionMethod;
use ReflectionNamedType;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;
use Symfony\Component\Routing\Requirement\Requirement;
use Symfony\Component\Security\Core\Authorization\Voter\AuthenticatedVoter;
use Symfony\Component\Security\Http\Attribute\IsGranted;
use function count;
use function lcfirst;
use function sprintf;

final class ActionTraitContractTest extends TestCase
{
    /**
     * @param list<array{name: string, type: string}> $parameters
     * @param array<string, string> $requirements
     */
    #[DataProvider('dataProviderActionContracts')]
    #[TestDox('The $family $action action retains its route, signature and authorization')]
    public function testActionContract(
        string $family,
        string $action,
        ?string $permission,
        string $path,
        string $httpMethod,
        array $parameters,
        array $requirements,
    ): void {
        $trait = sprintf('App\\Rest\\Traits\\Actions\\%s\\%sAction', $family, $action);
        $method = ReflectionMethod::createFromMethodName($trait . '::' . lcfirst($action) . 'Action');

        self::assertTrue($method->isPublic());

        $returnType = $method->getReturnType();

        self::assertInstanceOf(ReflectionNamedType::class, $returnType);
        self::assertSame(Response::class, $returnType->getName());
        self::assertFalse($returnType->allowsNull());
        self::assertCount(count($parameters), $method->getParameters());

        foreach ($method->getParameters() as $index => $parameter) {
            self::assertSame($parameters[$index]['name'], $parameter->getName());

            $type = $parameter->getType();

            self::assertInstanceOf(ReflectionNamedType::class, $type);
            self::assertSame($parameters[$index]['type'], $type->getName());
            self::assertFalse($type->allowsNull());
            self::assertFalse($parameter->isOptional());
        }

        $routes = $method->getAttributes(Route::class, ReflectionAttribute::IS_INSTANCEOF);

        self::assertCount(1, $routes);

        $route = $routes[0]->newInstance();

        self::assertSame($path, $route->path);
        self::assertSame([$httpMethod], $route->methods);
        self::assertSame($requirements, $route->requirements);

        $grants = $method->getAttributes(IsGranted::class, ReflectionAttribute::IS_INSTANCEOF);

        self::assertCount($permission === null ? 0 : 1, $grants);

        if ($permission !== null) {
            $grant = $grants[0]->newInstance();

            self::assertSame($permission, $grant->attribute);
            self::assertNull($grant->subject);
            self::assertSame([], $grant->methods);
        }
    }

    /**
     * @return Generator<string, array{
     *     string, string, string|null, string, string,
     *     list<array{name: string, type: string}>, array<string, string>
     * }>
     */
    public static function dataProviderActionContracts(): Generator
    {
        $families = [
            'Anon' => null,
            'Authenticated' => AuthenticatedVoter::IS_AUTHENTICATED_FULLY,
            'Logged' => Role::LOGGED->value,
            'User' => Role::USER->value,
            'Admin' => Role::ADMIN->value,
            'Root' => Role::ROOT->value,
        ];
        $request = [
            'name' => 'request',
            'type' => Request::class,
        ];
        $dto = [
            'name' => 'restDto',
            'type' => RestDtoInterface::class,
        ];
        $id = [
            'name' => 'id',
            'type' => 'string',
        ];
        $uuid = [
            'id' => Requirement::UUID_V1,
        ];
        $actions = [
            'Count' => ['/count', Request::METHOD_GET, [$request], []],
            'Create' => ['', Request::METHOD_POST, [$request, $dto], []],
            'Delete' => ['/{id}', Request::METHOD_DELETE, [$request, $id], $uuid],
            'Find' => ['', Request::METHOD_GET, [$request], []],
            'FindOne' => ['/{id}', Request::METHOD_GET, [$request, $id], $uuid],
            'Ids' => ['/ids', Request::METHOD_GET, [$request], []],
            'Patch' => ['/{id}', Request::METHOD_PATCH, [$request, $dto, $id], $uuid],
            'Update' => ['/{id}', Request::METHOD_PUT, [$request, $dto, $id], $uuid],
        ];

        foreach ($families as $family => $permission) {
            foreach ($actions as $action => [$path, $method, $parameters, $requirements]) {
                yield sprintf('%s %s', $family, $action) => [
                    $family,
                    $action,
                    $permission,
                    $path,
                    $method,
                    $parameters,
                    $requirements,
                ];
            }
        }
    }
}
