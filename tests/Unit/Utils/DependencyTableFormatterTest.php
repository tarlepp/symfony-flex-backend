<?php
declare(strict_types = 1);

namespace App\Tests\Unit\Utils;

use App\DTO\Command\OutdatedPackage;
use App\Utils\DependencyTableFormatter;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\TestCase;
use Symfony\Component\Console\Helper\TableSeparator;
use Symfony\Component\Console\Output\BufferedOutput;

final class DependencyTableFormatterTest extends TestCase
{
    #[TestDox('Empty groups are omitted and populated groups preserve row order and separators')]
    public function testGroupsPreserveRowsAndSeparators(): void
    {
        $formatter = new DependencyTableFormatter();
        $rows = [];
        $formatter->appendGroup($rows, 'empty', []);

        self::assertSame([], $rows);

        $formatter->appendGroup($rows, '.', [
            new OutdatedPackage('vendor/first', '1.0', 'Description', '1.1'),
            new OutdatedPackage('vendor/second', '2.0', warning: 'Check compatibility'),
        ]);
        $formatter->appendGroup($rows, 'empty', []);
        $formatter->appendGroup($rows, 'tools/other', [
            new OutdatedPackage('vendor/other', '3.0', latest: '3.1'),
        ]);

        self::assertSame(['.', 'vendor/first', 'Description', '1.0', '<fg=yellow>1.1</>'], $rows[0]);
        self::assertSame([''], $rows[1]);
        self::assertSame(['', 'vendor/second', '', '2.0', '<fg=yellow>2.0</>'], $rows[2]);
        self::assertSame([''], $rows[3]);
        self::assertSame(['', '', '<fg=red>Check compatibility</>'], $rows[4]);
        self::assertSame([''], $rows[5]);
        self::assertSame(
            ['', '', '<fg=yellow>There is newer version, but it\'s not compatible with current setup</>'],
            $rows[6],
        );
        self::assertInstanceOf(TableSeparator::class, $rows[7]);
        self::assertSame(['tools/other', 'vendor/other', '', '3.0', '<fg=yellow>3.1</>'], $rows[8]);
        self::assertCount(9, $rows);
    }

    #[TestDox('The formatter renders headers, package data and warnings in a console table')]
    public function testRenderProducesConsoleTable(): void
    {
        $formatter = new DependencyTableFormatter();
        $rows = [];
        $formatter->appendGroup($rows, '.', [
            new OutdatedPackage('vendor/package', '1.0', 'Description', '1.1', 'Review update'),
        ]);
        $output = new BufferedOutput();

        $formatter->render($output, $rows);
        $display = $output->fetch();

        self::assertStringContainsString('Dependency', $display);
        self::assertStringContainsString('vendor/package', $display);
        self::assertStringContainsString('Description', $display);
        self::assertStringContainsString('1.0', $display);
        self::assertStringContainsString('1.1', $display);
        self::assertStringContainsString('Review update', $display);
    }
}
