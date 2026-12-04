<?php
declare(strict_types = 1);

/**
 * /src/Validator/Constraints/LocaleValidator.php
 */

namespace App\Validator\Constraints;

use App\Service\Localization;
use Override;
use Symfony\Component\Validator\Constraint;
use Symfony\Component\Validator\ConstraintValidator;
use function in_array;

class LocaleValidator extends ConstraintValidator
{
    public function __construct(
        private readonly Localization $localization,
    ) {
    }

    /**
     * {@inheritDoc}
     */
    #[Override]
    public function validate(mixed $value, Constraint $constraint): void
    {
        if (in_array($value, $this->localization->getLocales(), true) !== true) {
            $this->context
                ->buildViolation(Locale::MESSAGE)
                ->setParameters([
                    '{{ locale }}' => (string)$value,
                ])
                ->setCode(Locale::INVALID_LOCALE)
                ->addViolation();
        }
    }
}
