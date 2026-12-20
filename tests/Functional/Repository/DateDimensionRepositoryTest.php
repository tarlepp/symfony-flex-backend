<?php
declare(strict_types = 1);

namespace App\Tests\Functional\Repository;

use App\Entity\DateDimension;
use App\Repository\DateDimensionRepository;
use DateTimeImmutable;
use PHPUnit\Framework\Attributes\TestDox;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Throwable;

final class DateDimensionRepositoryTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestDox('A flush-and-clear batch persists queued date entities')]
    public function testFlushAndClearPersistsQueuedDates(): void
    {
        $dates = self::getContainer()->get(DateDimensionRepository::class);
        $date = new DateDimension(new DateTimeImmutable('2001-02-03'));
        $dates->save($date, false);

        try {
            $dates->flushAndClearManagedEntities();

            self::assertNotNull($dates->find($date->getId()));
        } finally {
            $saved = $dates->find($date->getId());

            if ($saved !== null) {
                $dates->remove($saved);
            }
        }
    }
}
