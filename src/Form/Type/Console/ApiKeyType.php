<?php
declare(strict_types = 1);

/**
 * /src/Form/Type/Console/ApiKeyType.php
 */

namespace App\Form\Type\Console;

use App\DTO\ApiKey\ApiKey;
use App\Form\DataTransformer\ExpiresAtTransformer;
use App\Form\DataTransformer\UserGroupTransformer;
use App\Form\Type\FormTypeLabelInterface;
use App\Form\Type\Traits\AddBasicFieldToForm;
use App\Form\Type\Traits\UserGroupChoices;
use App\Resource\UserGroupResource;
use Override;
use Symfony\Component\Form\AbstractType;
use Symfony\Component\Form\Extension\Core\Type;
use Symfony\Component\Form\FormBuilderInterface;
use Symfony\Component\Form\FormTypeInterface;
use Symfony\Component\OptionsResolver\OptionsResolver;
use Throwable;

/**
 * @extends AbstractType<ApiKey>
 */
class ApiKeyType extends AbstractType
{
    use AddBasicFieldToForm;
    use UserGroupChoices;

    /**
     * Base form fields
     *
     * @var list<array{string, class-string<FormTypeInterface>, array<string, bool|string>}>
     */
    private static array $formFields = [
        [
            'description',
            Type\TextType::class,
            [
                FormTypeLabelInterface::LABEL => 'Description',
                FormTypeLabelInterface::REQUIRED => true,
                FormTypeLabelInterface::EMPTY_DATA => '',
            ],
        ],
        [
            'expiresAt',
            Type\TextType::class,
            [
                FormTypeLabelInterface::LABEL => 'Expires at (UTC, "YYYY-MM-DD HH:MM" or "never")',
                FormTypeLabelInterface::REQUIRED => false,
            ],
        ],
    ];

    public function __construct(
        private readonly UserGroupResource $userGroupResource,
        private readonly UserGroupTransformer $userGroupTransformer,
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
                'userGroups',
                Type\ChoiceType::class,
                [
                    'choices' => $this->getUserGroupChoices(),
                    'multiple' => true,
                    'required' => true,
                    'empty_data' => '',
                ],
            );

        $builder->get('expiresAt')
            ->addModelTransformer(new ExpiresAtTransformer());

        $builder->get('userGroups')
            ->addModelTransformer($this->userGroupTransformer);
    }

    #[Override]
    public function configureOptions(OptionsResolver $resolver): void
    {
        parent::configureOptions($resolver);

        $resolver->setDefaults([
            'data_class' => ApiKey::class,
        ]);
    }
}
