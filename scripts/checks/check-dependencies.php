<?php
declare(strict_types = 1);

/**
 * Run the existing dependency command without booting the application kernel.
 *
 * Usage:
 *   From the repository root on the Docker host or in the PHP container:
 *     make check-dependencies-latest
 *     make check-dependencies-minor
 *     make check-dependencies-patch
 *   Direct invocation from the repository root inside the PHP container:
 *     php scripts/checks/check-dependencies.php --help
 *
 * Requirements:
 *   Installed root Composer dependencies. Locked checks do not need application
 *   secrets, a database or installed tool dependencies.
 *
 * Details:
 *   Registers the existing Symfony command without booting the application
 *   kernel. Arguments and exit status belong to that command.
 *
 * Callers:
 *   Makefile:
 *     - `check-dependencies-latest` target.
 *     - `check-dependencies-minor` target.
 *     - `check-dependencies-patch` target.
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
