<?php
declare(strict_types = 1);

/**
 * /src/Form/Type/Console/UserGroupType.php
 */

namespace App\Form\Type\Console;

use App\DTO\UserGroup\UserGroup;
use App\Entity\Role;
use App\Form\Type\FormTypeLabelInterface;
use App\Form\Type\Traits\AddBasicFieldToForm;
use App\Resource\RoleResource;
use App\Security\RolesService;
use Override;
use Symfony\Component\Form\AbstractType;
use Symfony\Component\Form\Extension\Core\Type;
use Symfony\Component\Form\FormBuilderInterface;
use Symfony\Component\Form\FormTypeInterface;
use Symfony\Component\OptionsResolver\OptionsResolver;
use Throwable;
use function array_map;

/**
 * @extends AbstractType<UserGroup>
 */
class UserGroupType extends AbstractType
{
    use AddBasicFieldToForm;

    /**
     * Base form fields
     *
     * @var list<array{string, class-string<FormTypeInterface>, array<string, bool|string>}>
     */
    private static array $formFields = [
        [
            'name',
            Type\TextType::class,
            [
                FormTypeLabelInterface::LABEL => 'Group name',
                FormTypeLabelInterface::REQUIRED => true,
                FormTypeLabelInterface::EMPTY_DATA => '',
            ],
        ],
    ];

    public function __construct(
        private readonly RolesService $rolesService,
        private readonly RoleResource $roleResource,
    ) {
    }

    /**
     * {@inheritDoc}
     *
     * @throws Throwable
     */
    #[Override]
    public function buildForm(FormBuilderInterface $builder, array $options): void
    {
        parent::buildForm($builder, $options);

        $this->addBasicFieldToForm($builder, self::$formFields);

        $builder
            ->add(
                'role',
                Type\ChoiceType::class,
                [
                    FormTypeLabelInterface::LABEL => 'Role',
                    FormTypeLabelInterface::CHOICES => $this->getRoleEntityChoices(),
                    'choice_value' => static fn (?Role $role): string => $role?->getId() ?? '',
                    FormTypeLabelInterface::REQUIRED => true,
                ],
            );
    }

    #[Override]
    public function configureOptions(OptionsResolver $resolver): void
    {
        parent::configureOptions($resolver);

        $resolver->setDefaults([
            'data_class' => UserGroup::class,
        ]);
    }

    /**
     * Method to get choices array for user groups.
     *
     * @return array<string, string>
     *
     * @throws Throwable
     */
    public function getRoleChoices(): array
    {
        return array_map(static fn (Role $role): string => $role->getId(), $this->getRoleEntityChoices());
    }

    /**
     * @return array<string, Role>
     *
     * @throws Throwable
     */
    private function getRoleEntityChoices(): array
    {
        $choices = [];

        $iterator = function (Role $role) use (&$choices): void {
            $choices[$this->rolesService->getRoleLabel($role->getId())] = $role;
        };

        array_map($iterator, $this->roleResource->find());

        return $choices;
    }
}
