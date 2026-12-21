<?php
declare(strict_types = 1);

/**
 * /src/Rest/Criteria/ExpressionRenderer.php
 */

namespace App\Rest\Criteria;

use App\Rest\UuidHelper;
use App\Rest\UuidTypeResolver;
use Doctrine\ORM\Query\Expr\Composite;
use Doctrine\ORM\Query\Expr\Literal;
use Doctrine\ORM\QueryBuilder;
use InvalidArgumentException;
use Psr\Log\LoggerInterface;
use Ramsey\Uuid\Exception\InvalidUuidStringException;
use Stringable;
use function array_map;
use function call_user_func_array;
use function is_array;
use function is_bool;
use function max;
use function preg_match;
use function strtolower;

/**
 * @internal
 *
 * @phpstan-import-type Operand from Comparison
 * @phpstan-type ExpressionParameters list<string|array<array-key, Literal>>
 */
final class ExpressionRenderer
{
    public function __construct(
        private readonly LoggerInterface $logger,
        private readonly UuidTypeResolver $uuidTypeResolver,
    ) {
    }

    /**
     * @throws InvalidArgumentException
     */
    public function append(
        QueryBuilder $queryBuilder,
        Composite $expression,
        Group $criteria,
        int &$parameterCount,
    ): void {
        foreach ($criteria->children as $comparison) {
            if ($comparison instanceof Group) {
                $nestedExpression = $comparison->conjunction
                    ? $queryBuilder->expr()->andX()
                    : $queryBuilder->expr()->orX();

                $this->append($queryBuilder, $nestedExpression, $comparison, $parameterCount);

                $expression->add($nestedExpression);
            } else {
                $this->buildExpression($queryBuilder, $expression, $comparison, $parameterCount);
            }
        }
    }

    /**
     * @throws InvalidArgumentException
     */
    private function buildExpression(
        QueryBuilder $queryBuilder,
        Composite $expression,
        Comparison $comparison,
        int &$parameterCount,
    ): void {
        if (
            $comparison->value === []
            && ($comparison->operator === 'in' || $comparison->operator === 'notIn')
        ) {
            // Retain the field reference so Doctrine still validates its mapping.
            $isNull = $queryBuilder->expr()->isNull($comparison->field);
            $isNotNull = $queryBuilder->expr()->isNotNull($comparison->field);
            $expression->add($comparison->operator === 'in'
                ? $queryBuilder->expr()->andX($isNull, $isNotNull)
                : $queryBuilder->expr()->orX($isNull, $isNotNull));

            return;
        }

        $parameters = $this->determineComparisonAndParameters($queryBuilder, $comparison, $parameterCount);

        /** @var callable(string|array<array-key, Literal>...): (string|Stringable) $callable */
        $callable = [$queryBuilder->expr(), $comparison->operator];

        $expression->add(call_user_func_array($callable, $parameters));
    }

    /**
     * @return ExpressionParameters
     *
     * @throws InvalidArgumentException
     */
    private function determineComparisonAndParameters(
        QueryBuilder $queryBuilder,
        Comparison $comparison,
        int &$parameterCount,
    ): array {
        self::reserveParameter($queryBuilder, $parameterCount);

        $parameters = [$comparison->field];
        $lowercaseOperator = strtolower($comparison->operator);

        if ($lowercaseOperator !== 'isnull' && $lowercaseOperator !== 'isnotnull') {
            $parameters = $this->getComparisonParameters(
                $queryBuilder,
                $comparison,
                $lowercaseOperator,
                $parameters,
                $parameterCount,
            );
        }

        return $parameters;
    }

    /**
     * @param list<string> $parameters Expression arguments already containing the field name.
     * @param array<array-key, Operand> $value BETWEEN bounds or the elements of an IN/NOT IN comparison.
     *
     * @return ExpressionParameters
     */
    private function getParameters(
        QueryBuilder $queryBuilder,
        string $lowercaseOperator,
        array $parameters,
        array $value,
        int &$parameterCount,
    ): array {
        if ($lowercaseOperator === 'between') {
            $parameters[] = '?' . $parameterCount;
            $queryBuilder->setParameter(
                $parameterCount,
                $value[0],
                $this->uuidTypeResolver->getType((string)$value[0]),
            );

            self::reserveParameter($queryBuilder, $parameterCount);

            $parameters[] = '?' . $parameterCount;
            $queryBuilder->setParameter(
                $parameterCount,
                $value[1],
                $this->uuidTypeResolver->getType((string)$value[1]),
            );
        } else {
            $value = array_map(
                static function (string|int|float|bool|Stringable $element): string|int|float {
                    if (is_bool($element)) {
                        return $element ? 1 : '';
                    }

                    return $element instanceof Stringable ? (string)$element : $element;
                },
                $value,
            );

            try {
                $value = array_map(
                    static fn (string|int|float $value): string => UuidHelper::getBytes((string)$value),
                    $value,
                );
            } catch (InvalidUuidStringException $exception) {
                $this->logger->info($exception->getMessage());
            }

            $parameters[] = array_map(
                static fn (string|int|float $value): Literal => $queryBuilder->expr()->literal($value),
                $value,
            );
        }

        return $parameters;
    }

    private static function reserveParameter(QueryBuilder $queryBuilder, int &$parameterCount): void
    {
        foreach ($queryBuilder->getParameters() as $parameter) {
            $name = $parameter->getName();

            if (preg_match('/^[0-9]+$/D', $name) === 1) {
                $parameterCount = max($parameterCount, (int)$name);
            }
        }

        $parameterCount++;
    }

    /**
     * @param list<string> $parameters Expression arguments already containing the field name.
     *
     * @return ExpressionParameters
     */
    private function getComparisonParameters(
        QueryBuilder $queryBuilder,
        Comparison $comparison,
        string $lowercaseOperator,
        array $parameters,
        int &$parameterCount,
    ): array {
        if (is_array($comparison->value)) {
            $value = $comparison->value;

            $parameters = $this->getParameters($queryBuilder, $lowercaseOperator, $parameters, $value, $parameterCount);
        } else {
            $parameters[] = '?' . $parameterCount;

            $queryBuilder->setParameter(
                $parameterCount,
                $comparison->value,
                $this->uuidTypeResolver->getType((string)$comparison->value),
            );
        }

        return $parameters;
    }
}
