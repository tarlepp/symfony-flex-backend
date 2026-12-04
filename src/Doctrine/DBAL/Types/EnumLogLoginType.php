<?php
declare(strict_types = 1);

/**
 * /src/Doctrine/DBAL/Types/EnumLogLoginType.php
 */

namespace App\Doctrine\DBAL\Types;

use App\Enum\Interfaces\DatabaseEnumInterface;
use App\Enum\LogLogin;
use BackedEnum;
use Override;

class EnumLogLoginType extends EnumType
{
    #[Override]
    protected static string $name = Types::ENUM_LOG_LOGIN;

    /**
     * @psalm-var class-string<DatabaseEnumInterface&BackedEnum>
     */
    #[Override]
    protected static string $enum = LogLogin::class;
}
