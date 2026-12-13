<?php

declare(strict_types = 1);

/*
 * Inspect the exact Flex recipe inputs and affected paths without applying them.
 *
 * Called inside the PHP container by scripts/ci/recipe-updates.py. COMPOSER_PHAR
 * points to a temporary .phar symlink to the installed Composer executable.
 */

use Composer\Factory;
use Composer\IO\ConsoleIO;
use Composer\Package\Package;
use Symfony\Component\Console\Helper\HelperSet;
use Symfony\Component\Console\Input\ArgvInput;
use Symfony\Component\Console\Output\ConsoleOutput;
use Symfony\Flex\Configurator;
use Symfony\Flex\Downloader;
use Symfony\Flex\InformationOperation;
use Symfony\Flex\Lock;
use Symfony\Flex\Options;
use Symfony\Flex\Recipe;
use Symfony\Flex\Update\RecipeUpdate;

require 'phar://' . getenv('COMPOSER_PHAR') . '/vendor/autoload.php';
require 'vendor/autoload.php';

$name = $argv[1] ?? '';
$install = ($argv[2] ?? '') === '--install';
$input = new ArgvInput();
$input->setInteractive(false);
$io = new ConsoleIO($input, new ConsoleOutput(), new HelperSet());
$composer = Factory::create($io, null, true);
$lock = new Lock('symfony.lock');
$data = $lock->get($name);
$ref = $data['recipe']['ref'] ?? null;
$version = $data['recipe']['version'] ?? null;

if ($install && isset($data['recipe'])) {
    throw new RuntimeException("Recipe is already installed for {$name}");
}

if (!$install && (!is_string($ref) || !is_string($version))) {
    throw new RuntimeException("Recipe baseline is missing for {$name}");
}

$package = $composer->getRepositoryManager()->getLocalRepository()->findPackage($name, '*');

if ($install && null === $package) {
    throw new RuntimeException("Package is not installed for {$name}");
}

$package ??= new Package($name, $data['version'], $data['version']);
$downloader = new Downloader($composer, $io, $composer->getLoop()->getHttpDownloader());
$oldOperation = new InformationOperation($package);
if (!$install) {
    $oldOperation->setSpecificRecipeVersion($ref, $version);
}
$newOperation = new InformationOperation($package);
$oldData = $install
    ? ['manifests' => [$name => ['manifest' => []]], 'locks' => []]
    : $downloader->getRecipes([$oldOperation]);
$newData = $downloader->getRecipes([$newOperation]);

if (!isset($oldData['manifests'][$name], $newData['manifests'][$name], $newData['locks'][$name]['recipe']['ref'])) {
    throw new RuntimeException("Could not retrieve both recipe versions for {$name}");
}

$old = new Recipe(
    $package,
    $name,
    $oldOperation->getOperationType(),
    $oldData['manifests'][$name],
    $oldData['locks'][$name] ?? [],
);
$new = new Recipe(
    $package,
    $name,
    $newOperation->getOperationType(),
    $newData['manifests'][$name],
    $newData['locks'][$name],
);
$extra = $composer->getPackage()->getExtra();
$options = new Options(array_merge([
    'bin-dir' => 'bin',
    'conf-dir' => 'conf',
    'config-dir' => 'config',
    'src-dir' => 'src',
    'var-dir' => 'var',
    'public-dir' => 'public',
    'assets-dir' => 'assets',
    'root-dir' => $extra['symfony']['root-dir'] ?? '.',
    'runtime' => $extra['runtime'] ?? [],
], $extra), $io, $lock);
$update = new RecipeUpdate($old, $new, $lock, '.');
(new Configurator($composer, $io, $options))->populateUpdate($update);
$original = $update->getOriginalFiles();
$updated = $update->getNewFiles();
$paths = [];

foreach (array_unique(array_merge(array_keys($original), array_keys($updated))) as $path) {
    if (($original[$path] ?? null) !== ($updated[$path] ?? null)) {
        $paths[] = ['path' => $path, 'old_present' => isset($original[$path])];
    }
}

echo json_encode([
    'name' => $name,
    'old_ref' => $ref,
    'new_ref' => $new->getRef(),
    'paths' => $paths,
    'copy_from_package' => (bool)($old->getManifest()['copy-from-package'] ?? null)
        || (bool)($new->getManifest()['copy-from-package'] ?? null),
    'manifest_keys' => array_keys($new->getManifest()),
], JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES) . PHP_EOL;
