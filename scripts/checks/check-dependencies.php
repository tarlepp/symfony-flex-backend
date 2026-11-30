<?php
declare(strict_types = 1);

/**
 * Run the existing dependency command without booting the application kernel.
 *
 * Caller: make check-dependencies-{latest,minor,patch}, from the repository root
 * inside the PHP development container. Requires installed root dependencies,
 * not application secrets, a database or installed tool dependencies when locked.
 */

use App\Command\Utils\CheckDependencies;
use Symfony\Component\Console\Application;

if (!is_file(dirname(__DIR__, 2) . '/vendor/autoload.php')) {
    throw new LogicException('Dependencies are missing. Run Composer install before dependency checks.');
}

require dirname(__DIR__, 2) . '/vendor/autoload.php';

$application = new Application();
$application->addCommand(new CheckDependencies(dirname(__DIR__, 2)));
$application->setDefaultCommand('check-dependencies', true);

exit($application->run());
