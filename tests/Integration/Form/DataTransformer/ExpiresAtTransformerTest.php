<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Form/DataTransformer/ExpiresAtTransformerTest.php
 */

namespace App\Tests\Integration\Form\DataTransformer;

use App\Form\DataTransformer\ExpiresAtTransformer;
use DateTimeImmutable;
use Generator;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Form\Exception\TransformationFailedException;

final class ExpiresAtTransformerTest extends KernelTestCase
{
    #[TestDox('Test that `transform` method returns text that `reverseTransform` method accepts')]
    public function testThatTransformReturnsExpected(): void
    {
        $transformer = new ExpiresAtTransformer();

        self::assertSame('never', $transformer->transform(null));
        self::assertSame('invalid value', $transformer->transform('invalid value'));
        self::assertSame(
            '2100-01-01 00:00:30',
            $transformer->transform(new DateTimeImmutable('2100-01-01T02:00:30+02:00')),
        );
    }

    #[DataProvider('dataProviderTestThatReverseTransformReturnsExpected')]
    #[TestDox('Test that `reverseTransform` method returns `$expected` when using `$input` as input')]
    public function testThatReverseTransformReturnsExpected(?string $expected, ?string $input): void
    {
        self::assertSame(
            $expected,
            new ExpiresAtTransformer()
                ->reverseTransform($input)
                ?->format('Y-m-d H:i:s e'),
        );
    }

    #[DataProvider('dataProviderTestThatReverseTransformThrowsAnException')]
    #[TestDox('Test that `reverseTransform` method throws an exception when using `$input` as input')]
    public function testThatReverseTransformThrowsAnException(string $input): void
    {
        $this->expectException(TransformationFailedException::class);

        new ExpiresAtTransformer()
            ->reverseTransform($input);
    }

    /**
     * @return Generator<int, array{0: string|null, 1: string|null}>
     */
    public static function dataProviderTestThatReverseTransformReturnsExpected(): Generator
    {
        yield [null, null];
        yield [null, ''];
        yield [null, 'never'];
        yield ['2100-01-01 12:30:00 UTC', '2100-01-01 12:30'];
        yield ['2100-01-01 12:30:45 UTC', '2100-01-01 12:30:45'];
    }

    /**
     * @return Generator<int, array{0: string}>
     */
    public static function dataProviderTestThatReverseTransformThrowsAnException(): Generator
    {
        yield ['tomorrow'];
        yield ['2100-01-01'];
        yield ['2100-02-31 12:30'];
    }
}
