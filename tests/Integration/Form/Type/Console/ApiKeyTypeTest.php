<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Form/Type/Console/ApiKeyTypeTest.php
 */

namespace App\Tests\Integration\Form\Type\Console;

use App\DTO\ApiKey\ApiKey as ApiKeyDto;
use App\Entity\Role;
use App\Entity\UserGroup;
use App\Enum\Role as RoleEnum;
use App\Form\DataTransformer\UserGroupTransformer;
use App\Form\Type\Console\ApiKeyType;
use App\Resource\UserGroupResource;
use Override;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\MockObject\MockObject;
use Symfony\Component\EventDispatcher\EventDispatcherInterface;
use Symfony\Component\Form\Extension\Validator\ViolationMapper\ViolationMapperInterface;
use Symfony\Component\Form\PreloadedExtension;
use Symfony\Component\Form\Test\TypeTestCase;
use function array_keys;

final class ApiKeyTypeTest extends TypeTestCase
{
    #[Override]
    protected function setUp(): void
    {
        $this->dispatcher = self::createStub(EventDispatcherInterface::class);

        parent::setUp();
    }

    #[TestDox('Test that form submit with valid input data works as expected')]
    public function testSubmitValidData(): void
    {
        $resourceMock = $this->getUserGroupResourceMock();

        // Create new role entity for testing
        $roleEntity = new Role(RoleEnum::ADMIN->value);

        // Create new apiKey group entity
        $userGroupEntity = new UserGroup()
            ->setRole($roleEntity)
            ->setName('Some name');

        $resourceMock
            ->expects($this->once())
            ->method('find')
            ->willReturn([$userGroupEntity]);

        $resourceMock
            ->expects($this->once())
            ->method('findOne')
            ->with($userGroupEntity->getId())
            ->willReturn($userGroupEntity);

        // Create form
        $form = $this->factory->create(ApiKeyType::class);

        // Create new DTO object
        $dto = new ApiKeyDto()
            ->setDescription('description')
            ->setUserGroups([$userGroupEntity]);

        // Specify used form data
        $submitData = [
            'description' => 'description',
            'userGroups' => [$userGroupEntity->getId()],
        ];

        // submit the data to the form directly
        $form->submit($submitData);

        // Test that data transformers have not been failed
        self::assertTrue($form->isSynchronized());

        // Test that form data matches with the DTO mapping
        /** @var ApiKeyDto $formData */
        $formData = $form->getData();
        self::assertSame($dto->getId(), $formData->getId());
        self::assertSame($dto->getDescription(), $formData->getDescription());
        self::assertSame($dto->getUserGroups(), $formData->getUserGroups());

        // Check that form renders correctly
        $view = $form->createView();
        $children = $view->children;

        foreach (array_keys($submitData) as $key) {
            self::assertArrayHasKey($key, $children);
        }
    }

    /**
     * @return array<int, PreloadedExtension>
     */
    #[Override]
    protected function getExtensions(?ViolationMapperInterface $violationMapper = null): array
    {
        parent::getExtensions($violationMapper);

        $resourceMock = $this->getUserGroupResourceMock();

        // create a type instance with the mocked dependencies
        $type = new ApiKeyType($resourceMock, new UserGroupTransformer($resourceMock));

        return [
            // register the type instances with the PreloadedExtension
            new PreloadedExtension([$type], []),
        ];
    }

    /**
     * @psalm-return MockObject&UserGroupResource
     * @phpstan-return MockObject&UserGroupResource
     */
    private function getUserGroupResourceMock(): MockObject
    {
        /** @psalm-var MockObject&UserGroupResource|null $userGroupResourceMock */
        static $userGroupResourceMock = null;

        if ($userGroupResourceMock === null) {
            $userGroupResourceMock = $this->createMock(UserGroupResource::class);
        }

        return $userGroupResourceMock;
    }
}
