<?php
declare(strict_types = 1);

/**
 * /tests/Integration/DTO/src/AlternativeGetterDto.php
 */

namespace App\Tests\Integration\DTO\src;

use App\DTO\RestDto;
use App\Entity\Interfaces\EntityInterface;
use Override;

final class AlternativeGetterDto extends RestDto
{
    private bool $foo = false;

    private bool $bar = false;

    public function setFoo(bool $foo): self
    {
        $this->setVisited('foo');

        $this->foo = $foo;

        return $this;
    }

    public function isFoo(): bool
    {
        return $this->foo;
    }

    public function setBar(bool $bar): self
    {
        $this->setVisited('bar');

        $this->bar = $bar;

        return $this;
    }

    public function hasBar(): bool
    {
        return $this->bar;
    }

    #[Override]
    public function load(EntityInterface $entity): self
    {
        return $this;
    }
}
