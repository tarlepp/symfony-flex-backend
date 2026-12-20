<?php
declare(strict_types = 1);

namespace App\Tests\Unit\Utils;

use App\DTO\Command\OutdatedPackage;
use App\Utils\ComposerOutdatedParser;
use JsonException;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use PHPUnit\Framework\TestCase;
use Symfony\Component\Console\Exception\RuntimeException;
use function json_encode;

final class ComposerOutdatedParserTest extends TestCase
{
    #[TestDox('Installed discovery accepts empty Composer response $output')]
    #[TestWith(['[]'])]
    #[TestWith(['{"installed":[]}'])]
    public function testEmptyComposerResultsAreAccepted(string $output): void
    {
        self::assertSame([], ComposerOutdatedParser::parse($output, __DIR__));
    }

    #[TestDox('Locked discovery rejects missing locked package inventory $response')]
    #[TestWith(['[]'])]
    #[TestWith(['{"installed":[]}'])]
    #[TestWith(['{"locked":null}'])]
    public function testLockedDiscoveryRejectsMissingLockedPackageInventory(string $response): void
    {
        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessageIsOrContains("expected an object with a 'locked' package list.");

        ComposerOutdatedParser::parse($response, __DIR__, 'locked');
    }

    #[TestDox('Locked discovery preserves package order and fields')]
    public function testLockedDiscoveryPreservesPackages(): void
    {
        self::assertEquals(
            [
                new OutdatedPackage('vendor/first', '1.0.0', 'First', '1.1.0', 'Warning'),
                new OutdatedPackage('vendor/second', '2.0.0'),
            ],
            ComposerOutdatedParser::parse(
                '{"locked":[{"name":"vendor/first","version":"1.0.0","description":"First",'
                . '"latest":"1.1.0","warning":"Warning"},{"name":"vendor/second","version":"2.0.0"}]}',
                __DIR__,
                'locked',
            ),
        );
    }

    #[TestDox('Composer package fields are preserved in the parsed report')]
    #[TestWith([
        '{"name":"vendor/package","version":"1.0.0","description":"Example","latest":"1.1.0","warning":"Warning"}',
        'Example',
        '1.1.0',
        'Warning',
    ])]
    #[TestWith(['{"name":"vendor/package","version":"1.0.0"}'])]
    #[TestWith(['{"name":"vendor/package","version":"1.0.0","description":null}'])]
    #[TestWith([
        '{"name":"vendor/package","version":"1.0.0","description":"","latest":"","warning":""}',
        '',
        '',
        '',
    ])]
    public function testValidComposerPackagesArePreserved(
        string $package,
        ?string $description = null,
        ?string $latest = null,
        ?string $warning = null,
    ): void {
        self::assertEquals(
            [new OutdatedPackage('vendor/package', '1.0.0', $description, $latest, $warning)],
            ComposerOutdatedParser::parse('{"installed":[' . $package . ']}', __DIR__),
        );
    }

    #[TestDox('Invalid Composer response $output is rejected')]
    #[TestWith(['null'])]
    #[TestWith(['true'])]
    #[TestWith(['42'])]
    #[TestWith(['"unexpected"'])]
    #[TestWith(['[{}]'])]
    #[TestWith(['{}'])]
    #[TestWith(['{"installed":null}'])]
    #[TestWith(['{"installed":"unexpected"}'])]
    #[TestWith(['{"installed":{}}'])]
    #[TestWith(['{"installed":[null]}'])]
    #[TestWith(['{"installed":[{}]}'])]
    #[TestWith(['{"installed":[{"name":"","version":"1.0.0"}]}'])]
    #[TestWith(['{"installed":[{"name":42,"version":"1.0.0"}]}'])]
    #[TestWith(['{"installed":[{"name":"vendor/package","version":null}]}'])]
    #[TestWith(['{"installed":[{"name":"vendor/package","version":"1.0.0","description":[]}]}'])]
    #[TestWith(['{"installed":[{"name":"vendor/package","version":"1.0.0","latest":null}]}'])]
    #[TestWith(['{"installed":[{"name":"vendor/package","version":"1.0.0","warning":false}]}'])]
    public function testInvalidComposerResponsesAreRejected(string $output): void
    {
        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessageIsOrContains("Invalid Composer response in '/project/tools/example':");

        ComposerOutdatedParser::parse($output, '/project/tools/example');
    }

    #[TestDox('Invalid required package field $field is identified in the error')]
    #[TestWith(['name', null, true])]
    #[TestWith(['name', null, false])]
    #[TestWith(['name', ''])]
    #[TestWith(['name', 42])]
    #[TestWith(['version', null, true])]
    #[TestWith(['version', null, false])]
    #[TestWith(['version', ''])]
    #[TestWith(['version', []])]
    public function testRequiredPackageFieldErrorsIdentifyTheField(
        string $field,
        mixed $value,
        bool $missing = false,
    ): void {
        /** @var array<string, mixed> $package */
        $package = [
            'name' => 'vendor/package',
            'version' => '1.0.0',
        ];

        if ($missing) {
            unset($package[$field]);
        } else {
            /** @psalm-suppress MixedAssignment Intentional malformed response value. */
            $package[$field] = $value;
        }

        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessageIs(
            "Invalid Composer response in '/project/tools/example': package at index 0"
            . " requires a non-empty string '" . $field . "'.",
        );

        ComposerOutdatedParser::parse(
            json_encode([
                'installed' => [$package],
            ], JSON_THROW_ON_ERROR),
            '/project/tools/example',
        );
    }

    #[TestDox('Invalid optional package field $field is identified in the error')]
    #[TestWith(['description', []])]
    #[TestWith(['description', false])]
    #[TestWith(['latest', null])]
    #[TestWith(['latest', 42])]
    #[TestWith(['warning', null])]
    #[TestWith(['warning', []])]
    public function testOptionalPackageFieldErrorsIdentifyTheField(string $field, mixed $value): void
    {
        $package = [
            'name' => 'vendor/package',
            'version' => '1.0.0',
            $field => $value,
        ];

        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessageIs(
            "Invalid Composer response in '/project/tools/example': package at index 0"
            . " has an invalid '" . $field . "' field.",
        );

        ComposerOutdatedParser::parse(
            json_encode([
                'installed' => [$package],
            ], JSON_THROW_ON_ERROR),
            '/project/tools/example',
        );
    }

    #[TestDox('Malformed Composer JSON identifies the dependency group')]
    public function testMalformedComposerJsonIdentifiesTheGroup(): void
    {
        $this->expectException(JsonException::class);
        $this->expectExceptionMessageIsOrContains("Invalid Composer JSON in '/project/tools/example':");

        ComposerOutdatedParser::parse('{"installed":', '/project/tools/example');
    }
}
