<?php
declare(strict_types = 1);

/**
 * /tests/Utils/PhpUnitUtil.php
 */

namespace App\Tests\Utils;

use App\Doctrine\DBAL\Types\Types as AppTypes;
use App\Entity\Role;
use App\Enum\Language;
use App\Enum\Locale;
use App\Enum\LogLogin;
use DateTime;
use DateTimeImmutable;
use Doctrine\DBAL\Types\Type;
use Exception;
use LogicException;
use Ramsey\Uuid\UuidInterface;
use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use ReflectionClass;
use ReflectionEnum;
use ReflectionException;
use ReflectionMethod;
use RegexIterator;
use stdClass;
use Symfony\Bundle\FrameworkBundle\Console\Application;
use Symfony\Component\Console\Input\ArrayInput;
use Symfony\Component\Console\Output\ConsoleOutput;
use Symfony\Component\Console\Output\OutputInterface;
use Symfony\Component\HttpKernel\KernelInterface;
use Throwable;
use UnitEnum;
use function array_key_exists;
use function class_exists;
use function explode;
use function is_string;
use function ltrim;
use function serialize;
use function sprintf;
use function str_contains;
use function substr_count;

final class PhpUnitUtil
{
    final public const string TYPE_INT = 'int';
    final public const string TYPE_INTEGER = 'integer';
    final public const string TYPE_STRING = 'string';
    final public const string TYPE_ARRAY = 'array';
    final public const string TYPE_JSON = 'json';
    final public const string TYPE_BOOL = 'bool';
    final public const string TYPE_BOOLEAN = 'boolean';
    final public const string TYPE_CUSTOM_CLASS = 'CustomClass';
    final public const string TYPE_ENUM = 'ENUM';

    /**
     * @var array<string, array<array-key, mixed>|bool|int|object|string>
     */
    private static array $validValueCache = [];

    /**
     * @var array<string, stdClass|DateTime|string>
     */
    private static array $invalidValueCache = [];

    /**
     * @codeCoverageIgnore
     *
     * @throws Exception
     */
    public static function loadFixtures(KernelInterface $kernel): void
    {
        $application = new Application($kernel);
        $application->setAutoExit(false);

        $input = new ArrayInput([
            'command' => 'doctrine:fixtures:load',
            '--no-interaction' => true,
            '--quiet' => true,
        ]);

        $input->setInteractive(false);

        $application->run($input, new ConsoleOutput(OutputInterface::VERBOSITY_QUIET));
    }

    /**
     * @codeCoverageIgnore
     *
     * @return array<int, string>
     */
    public static function recursiveFileSearch(string $folder, string $pattern): array
    {
        $dir = new RecursiveDirectoryIterator($folder);
        $ite = new RecursiveIteratorIterator($dir);

        /** @var array<int, string> $files */
        $files = new RegexIterator($ite, $pattern, RegexIterator::GET_MATCH); // @phpstan-ignore-line
        $fileList = [];

        foreach ($files as $file) {
            $fileList[] = $file[0];
        }

        return $fileList;
    }

    /**
     * Method to call specified 'protected' or 'private' method on given class.
     *
     * @param object $object The instantiated instance of your class
     * @param non-empty-string $name The name of your private/protected method
     * @param array<int, mixed> $args Method arguments
     *
     * @throws ReflectionException
     */
    public static function callMethod(object $object, string $name, array $args): mixed
    {
        return self::getMethod($object, $name)->invokeArgs($object, $args);
    }

    /**
     * Get a private or protected method for testing/documentation purposes.
     * How to use for MyClass->foo():
     *      $cls = new MyClass();
     *      $foo = PHPUnitUtil::getPrivateMethod($cls, 'foo');
     *      $foo->invoke($cls, $...);
     *
     * @param object $object The instantiated instance of your class
     * @param non-empty-string $name The name of your private/protected method
     *
     * @return ReflectionMethod The method you asked for
     *
     * @throws ReflectionException
     */
    public static function getMethod(object $object, string $name): ReflectionMethod
    {
        return new ReflectionClass($object)
            ->getMethod($name);
    }

    /**
     * Helper method to get any property value from given class.
     *
     * @param non-empty-string $property
     *
     * @throws ReflectionException
     */
    public static function getProperty(string $property, object $object): mixed
    {
        return new ReflectionClass($object::class)
            ->getProperty($property)
            ->getValue($object);
    }

    public static function getType(Type|string|null $type): string
    {
        $exception = new LogicException(
            sprintf(
                "Currently type '%s' is not supported within type normalizer",
                $type instanceof Type ? $type::class : (string)$type,
            ),
        );

        return match ($type) {
            'time', 'date', 'datetime' => DateTime::class,
            'time_immutable', 'date_immutable', 'datetime_immutable' => DateTimeImmutable::class,
            AppTypes::ENUM_LANGUAGE => Language::class,
            AppTypes::ENUM_LOCALE => Locale::class,
            AppTypes::ENUM_LOG_LOGIN => LogLogin::class,
            self::TYPE_INT, self::TYPE_INTEGER => self::TYPE_INT,
            self::TYPE_STRING, 'bigint', 'text' => self::TYPE_STRING,
            self::TYPE_JSON => self::TYPE_JSON,
            self::TYPE_ARRAY => self::TYPE_ARRAY,
            self::TYPE_BOOL, self::TYPE_BOOLEAN => self::TYPE_BOOL,
            default => throw $exception,
        };
    }

    /**
     * Helper method to override any property value within given class.
     *
     * @param non-empty-string $property
     * @param UuidInterface|array<array-key, string>|null $value
     *
     * @throws ReflectionException
     */
    public static function setProperty(string $property, UuidInterface|array|null $value, object $object): void
    {
        new ReflectionClass($object::class)
            ->getProperty($property)
            ->setValue($object, $value);
    }

    /**
     * Helper method to get valid value for specified type.
     *
     * @param array<array-key, mixed>|null $meta
     *
     * @return array<array-key, mixed>|bool|int|object|string
     *
     * @throws Throwable
     */
    public static function getValidValueForType(string $type, ?array $meta = null): array|bool|int|object|string
    {
        $cacheKey = $type . serialize($meta);

        if (!array_key_exists($cacheKey, self::$validValueCache)) {
            self::$validValueCache[$cacheKey] = self::getValidValue($meta, $type);
        }

        return self::$validValueCache[$cacheKey];
    }

    /**
     * Helper method to get invalid value for specified type.
     *
     * @throws Throwable
     */
    public static function getInvalidValueForType(string $type): DateTime|stdClass|string
    {
        if ($type !== stdClass::class && substr_count($type, '\\') > 1) {
            $type = self::TYPE_CUSTOM_CLASS;
        }

        if (!array_key_exists($type, self::$invalidValueCache)) {
            if (str_contains($type, '|')) {
                $output = self::getInvalidValueForType(explode('|', $type)[0]);
            } elseif (str_contains($type, '[]')) {
                $output = self::getInvalidValueForType(self::TYPE_ARRAY);
            } else {
                $output = match ($type) {
                    stdClass::class, DateTimeImmutable::class => new DateTime(),
                    self::TYPE_CUSTOM_CLASS,
                    self::TYPE_INT,
                    self::TYPE_INTEGER,
                    self::TYPE_STRING,
                    self::TYPE_ARRAY,
                    self::TYPE_BOOL,
                    self::TYPE_BOOLEAN,
                    DateTime::class,
                    'enumLanguage',
                    'enumLocale',
                    'enumLogLogin' => new stdClass(),
                    default => throw new LogicException(
                        sprintf("Cannot create invalid value for type '%s'.", $type),
                    ),
                };
            }

            self::$invalidValueCache[$type] = $output;
        }

        return self::$invalidValueCache[$type];
    }

    /**
     * @param array<array-key, mixed>|null $meta
     *
     * @return array<array-key, mixed>|bool|int|object|string
     *
     * @throws Throwable
     */
    private static function getValidValue(
        ?array $meta,
        string $type,
    ): array|bool|int|object|string {
        $meta ??= [];

        $class = stdClass::class;
        $params = [null];
        $enumValue = null;

        if (substr_count($type, '\\') > 1 && !str_contains($type, '|')) {
            $class = $meta !== [] && array_key_exists('targetEntity', $meta) ? $meta['targetEntity'] : $type;

            if (!is_string($class) || !class_exists($class)) {
                throw new LogicException('Target entity must be an existing class name.');
            }

            $type = self::TYPE_CUSTOM_CLASS;

            if (new ReflectionClass($class)->isEnum()) {
                $type = self::TYPE_ENUM;
                /** @var class-string<UnitEnum> $enumClass */
                $enumClass = $class;
                $enumValue = self::getFirstEnumCase(new ReflectionEnum($enumClass));
            } else {
                $class = $class[0] === '\\' ? ltrim($class, '\\') : $class;
            }

            if ($class === Role::class) {
                $params = ['Some Role'];
            }
        }

        $output = match ($type) {
            self::TYPE_ENUM => $enumValue,
            self::TYPE_CUSTOM_CLASS => new $class(...$params),
            self::TYPE_INT, self::TYPE_INTEGER => 666,
            self::TYPE_STRING => 'Some text here',
            self::TYPE_ARRAY => ['some', self::TYPE_ARRAY, 'here'],
            self::TYPE_BOOL, self::TYPE_BOOLEAN => true,
            DateTime::class => new DateTime(),
            DateTimeImmutable::class => new DateTimeImmutable(),
            default => null,
        };

        if (str_contains($type, '|')) {
            $output = self::getValidValueForType(explode('|', $type)[0], $meta);
        } elseif (str_contains($type, '[]')) {
            /** @var array<mixed, object> $output */
            $output = self::getValidValueForType(self::TYPE_ARRAY, $meta);
        }

        return $output ?? throw new LogicException(sprintf("Cannot create valid value for type '%s'.", $type));
    }

    private static function getFirstEnumCase(ReflectionEnum $enum): UnitEnum
    {
        $enumCase = $enum->getCases()[0] ?? null;

        return $enumCase?->getValue()
            ?? throw new LogicException(sprintf("Enum '%s' has no cases.", $enum->getName()));
    }
}
