<?php
declare(strict_types = 1);

use ComposerUnused\ComposerUnused\Configuration\Configuration;
use ComposerUnused\ComposerUnused\Configuration\NamedFilter;

return static function (Configuration $configuration): Configuration {
    // These requirements are consumed outside the PHP symbols scanned by composer-unused.
    $configurationDependencies = [
        'ext-apcu',
        'ext-pdo',
        'doctrine/doctrine-bundle',
        'doctrine/doctrine-migrations-bundle',
        'nelmio/cors-bundle',
    ];
    $composerDependencies = [
        'cweagans/composer-patches',
        'symfony/flex',
    ];
    $runtimeDependencies = [
        'ext-iconv',
        'ext-random',
        'symfony/dotenv',
        'symfony/runtime',
    ];

    foreach (array_merge($configurationDependencies, $composerDependencies, $runtimeDependencies) as $package) {
        $configuration->addNamedFilter(NamedFilter::fromString($package));
    }

    return $configuration;
};
