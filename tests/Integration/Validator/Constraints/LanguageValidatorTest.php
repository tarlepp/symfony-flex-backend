<?php
declare(strict_types = 1);

/**
 * /src/Validator/Constraints/LanguageValidatorTest.php
 */

namespace App\Tests\Integration\Validator\Constraints;

use App\Service\Localization;
use App\Validator\Constraints\Language;
use App\Validator\Constraints\LanguageValidator;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Validator\Context\ExecutionContextInterface;
use Symfony\Component\Validator\Violation\ConstraintViolationBuilderInterface;

final class LanguageValidatorTest extends KernelTestCase
{
    #[TestDox('Test that `LanguageValidator::validate` method calls expected service methods')]
    public function testThatValidateCallsExpectedMethods(): void
    {
        $localizationMock = $this->getMockBuilder(Localization::class)->disableOriginalConstructor()->getMock();
        $contextMock = $this->getMockBuilder(ExecutionContextInterface::class)->getMock();
        $builderMock = $this->createMock(ConstraintViolationBuilderInterface::class);

        $localizationMock
            ->expects($this->once())
            ->method('getLanguages')
            ->willReturn(['bar']);

        $contextMock
            ->expects($this->once())
            ->method('buildViolation')
            ->with(Language::MESSAGE)
            ->willReturn($builderMock);

        $builderMock
            ->expects($this->once())
            ->method('setParameters')
            ->with([
                '{{ language }}' => 'foo',
            ])
            ->willReturn($builderMock);

        $builderMock
            ->expects($this->once())
            ->method('setCode')
            ->with(Language::INVALID_LANGUAGE)
            ->willReturn($builderMock);

        $builderMock
            ->expects($this->once())
            ->method('addViolation');

        // Run validator
        new LanguageValidator($localizationMock)
            ->validateInContext('foo', new Language(), $contextMock);
    }
}
