<?php
declare(strict_types = 1);

namespace App\Utils;

use App\DTO\Command\OutdatedPackage;
use Symfony\Component\Console\Helper\Table;
use Symfony\Component\Console\Helper\TableSeparator;
use Symfony\Component\Console\Output\OutputInterface;
use function array_filter;
use function array_map;
use function max;
use function min;
use function strlen;

final class DependencyTableFormatter
{
    /**
     * @param array<int, array<int, string>|TableSeparator> $rows
     * @param list<OutdatedPackage> $packages
     */
    public function appendGroup(array &$rows, string $groupPath, array $packages): void
    {
        foreach ($packages as $index => $package) {
            $relativePath = '';

            if ($index === 0) {
                if ($rows !== []) {
                    $rows[] = new TableSeparator();
                }

                $relativePath = $groupPath;
            } else {
                $rows[] = [''];
            }

            $rows[] = $this->getPackageRow($relativePath, $package);

            if ($package->warning !== null) {
                $rows[] = [''];
                $rows[] = ['', '', '<fg=red>' . $package->warning . '</>'];
            }

            if ($package->latest === null) {
                $rows[] = [''];
                $rows[] = [
                    '',
                    '',
                    '<fg=yellow>There is newer version, but it\'s not compatible with current setup</>',
                ];
            }
        }
    }

    /**
     * @param array<int, array<int, string>|TableSeparator> $rows
     */
    public function render(OutputInterface $output, array $rows): void
    {
        $packageNameLength = max(
            array_map(
                static fn (array $row): int => isset($row[1]) ? strlen($row[1]) : 0,
                array_filter($rows, static fn (mixed $row): bool => !$row instanceof TableSeparator),
            ) + [0],
        );

        $style = clone Table::getStyleDefinition('box');
        $style->setCellHeaderFormat('<info>%s</info>');

        $table = new Table($output);
        $table->setHeaders($this->getHeaders());
        $table->setRows($rows);
        $table->setStyle($style);

        $this->setTableColumnWidths($packageNameLength, $table);
        $table->render();
    }

    /**
     * @return array<int, string>
     */
    private function getHeaders(): array
    {
        return [
            'Path',
            'Dependency',
            'Description',
            'Version',
            'New version',
        ];
    }

    /**
     * @return array{0: string, 1: string, 2: string, 3: string, 4: string}
     */
    private function getPackageRow(string $relativePath, OutdatedPackage $data): array
    {
        return [
            $relativePath,
            $data->name,
            $data->description ?? '',
            $data->version,
            '<fg=yellow>' . ($data->latest ?? $data->version) . '</>',
        ];
    }

    private function setTableColumnWidths(int $packageNameLength, Table $table): void
    {
        $headers = $this->getHeaders();
        $packageNameLength = max(strlen($headers[1]), min($packageNameLength, 95 - strlen($headers[2])));

        $widths = [
            23,
            $packageNameLength,
            95 - $packageNameLength,
            10,
            11,
        ];

        foreach ($widths as $columnIndex => $width) {
            $table->setColumnWidth($columnIndex, $width);
            $table->setColumnMaxWidth($columnIndex, $width);
        }
    }
}
