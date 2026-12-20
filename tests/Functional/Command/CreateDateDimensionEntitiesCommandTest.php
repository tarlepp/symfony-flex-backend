<?php
declare(strict_types = 1);

namespace App\Tests\Functional\Command;

use App\Repository\DateDimensionRepository;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Console\Application;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Tester\CommandTester;
use Throwable;

final class CreateDateDimensionEntitiesCommandTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('Date generation persists the complete range across the batch boundary, including leap day')]
    public function testDateGenerationPersistsAllBatches(): void
    {
        $application = new Application(self::bootKernel());
        $repository = self::getContainer()->get(DateDimensionRepository::class);
        $tester = new CommandTester($application->find('utils:create-date-dimension-entities'));
        $tester->setInputs(['1970', '1972']);

        try {
            self::assertSame(Command::SUCCESS, $tester->execute([], [
                'interactive' => true,
            ]));
            self::assertSame(1096, $repository->countAdvanced());
            self::assertCount(1, $repository->findBy([
                'year' => 1970,
                'month' => 1,
                'day' => 1,
            ]));
            self::assertCount(1, $repository->findBy([
                'year' => 1972,
                'month' => 2,
                'day' => 29,
            ]));
            self::assertCount(1, $repository->findBy([
                'year' => 1972,
                'month' => 12,
                'day' => 31,
            ]));
        } finally {
            $repository->reset();
        }
    }
}
