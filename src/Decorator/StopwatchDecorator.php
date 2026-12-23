<?php
declare(strict_types = 1);

/**
 * /src/Decorator/StopwatchDecorator.php
 */

namespace App\Decorator;

use App\Entity\Interfaces\EntityInterface;
use Closure;
use Psr\Log\LoggerInterface;
use ReflectionClass;
use ReflectionIntersectionType;
use ReflectionMethod;
use ReflectionNamedType;
use ReflectionType;
use ReflectionUnionType;
use RuntimeException;
use Symfony\Component\Stopwatch\Stopwatch;
use Throwable;
use function array_any;
use function array_filter;
use function array_map;
use function implode;
use function in_array;
use function is_object;
use function str_contains;
use function str_replace;
use function uniqid;
use function var_export;

readonly class StopwatchDecorator
{
    public function __construct(
        private Stopwatch $stopwatch,
        private LoggerInterface $logger,
    ) {
    }

    /**
     * Decorates a service with stopwatch timing interceptors.
     *
     * @template T of object
     *
     * @param T $service
     *
     * @return T
     */
    public function decorate(object $service): object
    {
        $reflection = new ReflectionClass($service);

        if ($this->shouldSkipDecoration($reflection)) {
            return $service;
        }

        [$prefixInterceptors, $suffixInterceptors] = $this->getPrefixAndSuffixInterceptors($reflection);

        /** @var T */
        return $this->createProxy($service, $reflection, $prefixInterceptors, $suffixInterceptors) ?? $service;
    }

    // Validation methods

    /**
     * @param ReflectionClass<object> $class
     */
    private function shouldSkipDecoration(ReflectionClass $class): bool
    {
        return $class->getFileName() === false
            || $class->isFinal()
            || $this->hasFinalPublicInstanceMethods($class)
            || $this->isExcludedClassName($class->getName());
    }

    /**
     * @param ReflectionClass<object> $class
     */
    private function hasFinalPublicInstanceMethods(ReflectionClass $class): bool
    {
        // Final methods cannot be forwarded and would access uninitialized proxy state.
        return array_any(
            $class->getMethods(ReflectionMethod::IS_PUBLIC),
            static fn ($method) => $method->isFinal() && !$method->isStatic(),
        );
    }

    private function isExcludedClassName(string $className): bool
    {
        return str_contains($className, 'RequestStack')
            || str_contains($className, 'Mock_')
            || str_contains($className, 'StopwatchProxy_');
    }

    // Interceptor creation methods

    /**
     * @param ReflectionClass<object> $class
     *
     * @return array{0: array<string, Closure>, 1: array<string, Closure>}
     */
    private function getPrefixAndSuffixInterceptors(ReflectionClass $class): array
    {
        $className = $class->getName();

        $prefixInterceptors = [];
        $suffixInterceptors = [];

        $methods = $this->getProxyableMethods($class);

        $stopwatch = $this->stopwatch;
        $decorator = $this;

        foreach ($methods as $method) {
            $methodName = $method->getName();
            $eventName = "{$class->getShortName()}->{$methodName}";

            $prefixInterceptors[$methodName] = $this->createPrefixInterceptor($eventName, $className, $stopwatch);
            $suffixInterceptors[$methodName] = $this->createSuffixInterceptor($eventName, $stopwatch, $decorator);
        }

        return [$prefixInterceptors, $suffixInterceptors];
    }

    private function createPrefixInterceptor(string $eventName, string $className, Stopwatch $stopwatch): Closure
    {
        return static function () use ($eventName, $className, $stopwatch): void {
            $stopwatch->start($eventName, $className);
        };
    }

    private function createSuffixInterceptor(
        string $eventName,
        Stopwatch $stopwatch,
        self $decorator,
    ): Closure {
        return static function (
            mixed $proxy,
            mixed $instance,
            mixed $method,
            mixed $params,
            mixed &$returnValue,
            ?Throwable $failure,
        ) use (
            $eventName,
            $stopwatch,
            $decorator,
        ): void {
            try {
                $stopwatch->stop($eventName);
            } catch (Throwable $timingFailure) {
                if ($failure === null) {
                    throw $timingFailure;
                }

                try {
                    $decorator->logger->error(
                        'StopwatchDecorator: Failed to stop event {event}: {message}',
                        [
                            'event' => $eventName,
                            'message' => $timingFailure->getMessage(),
                            'exception' => $timingFailure,
                        ],
                    );
                } catch (Throwable $loggingFailure) {
                    throw new RuntimeException(
                        'StopwatchDecorator: Timing cleanup failed (' . $timingFailure->getMessage()
                            . '); logging also failed (' . $loggingFailure->getMessage() . ').',
                        0,
                        $failure,
                    );
                }
            }

            if ($failure === null && is_object($instance)) {
                $decorator->decorateReturnValueSafely($returnValue, $instance);
            }
        };
    }

    private function decorateReturnValue(mixed &$returnValue): void
    {
        if (
            is_object($returnValue)
            && !$returnValue instanceof EntityInterface
            && !$this->isAlreadyProxied($returnValue)
        ) {
            $returnValue = $this->decorate($returnValue);
        }
    }

    private function decorateReturnValueSafely(mixed &$returnValue, object $wrappedInstance): void
    {
        // Don't decorate if the return value is the wrapped instance itself (fluent interface)
        if ($returnValue === $wrappedInstance) {
            return;
        }

        $this->decorateReturnValue($returnValue);
    }

    private function isAlreadyProxied(object $obj): bool
    {
        return str_contains($obj::class, 'StopwatchProxy_');
    }

    // Proxy creation methods

    /**
     * @param ReflectionClass<object> $reflection
     * @param array<string, Closure> $prefixInterceptors
     * @param array<string, Closure> $suffixInterceptors
     */
    private function createProxy(
        object $service,
        ReflectionClass $reflection,
        array $prefixInterceptors,
        array $suffixInterceptors,
    ): ?object {
        $className = $reflection->getName();
        $uniqueId = str_replace('.', '_', uniqid('', true));
        $proxyClassName = 'StopwatchProxy_' . str_replace('\\', '_', $className) . '_' . $uniqueId;

        try {
            $classCode = $this->generateProxyClass(
                $proxyClassName,
                $className,
                $reflection,
            );

            // phpcs:ignore Squiz.PHP.Eval
            eval($classCode);

            /** @psalm-suppress InvalidStringClass */
            return new $proxyClassName($service, $prefixInterceptors, $suffixInterceptors);
            // @codeCoverageIgnoreStart
        } catch (Throwable $e) {
            $this->logger->error(
                'StopwatchDecorator: Failed to create proxy for {class}: {message}',
                [
                    'class' => $service::class,
                    'message' => $e->getMessage(),
                    'exception' => $e,
                ],
            );

            return null;
        }
        // @codeCoverageIgnoreEnd
    }

    // Proxy class generation methods

    /**
     * @param ReflectionClass<object> $reflection
     */
    private function generateProxyClass(
        string $proxyClassName,
        string $originalClassName,
        ReflectionClass $reflection,
    ): string {
        $methods = $this->getProxyableMethods($reflection);
        $methodsCode = $this->generateProxyMethods($methods);

        // phpcs:disable PSR1.Classes.ClassDeclaration.MultipleClasses
        return <<<CODE

class {$proxyClassName} extends {$originalClassName} {
    private object \$wrappedInstance;
    private array \$prefixInterceptors;
    private array \$suffixInterceptors;

    public function __construct(object \$wrappedInstance, array \$prefixInterceptors, array \$suffixInterceptors) {
        \$this->wrappedInstance = \$wrappedInstance;
        \$this->prefixInterceptors = \$prefixInterceptors;
        \$this->suffixInterceptors = \$suffixInterceptors;
    }
{$methodsCode}
}
CODE;
        // phpcs:enable PSR1.Classes.ClassDeclaration.MultipleClasses
    }

    /**
     * @param array<ReflectionMethod> $methods
     */
    private function generateProxyMethods(array $methods): string
    {
        $methodsCode = '';

        foreach ($methods as $method) {
            $methodsCode .= $this->generateProxyMethod($method);
        }

        return $methodsCode;
    }

    private function generateProxyMethod(ReflectionMethod $method): string
    {
        $methodName = $method->getName();
        [$paramsList, $argsList] = $this->buildMethodParameters($method);
        [$returnType, $isVoid] = $this->getMethodReturnType($method);
        $parameterNames = array_map(static fn ($parameter): string => $parameter->getName(), $method->getParameters());
        $failureVariable = self::getLocalVariable('__stopwatchFailure', $parameterNames);
        $returnVariable = self::getLocalVariable('__stopwatchReturnValue', $parameterNames);
        $methodBody = $this->generateMethodBody($methodName, $argsList, $isVoid, $failureVariable, $returnVariable);

        return <<<CODE

    public function {$methodName}({$paramsList}){$returnType} {
        if (isset(\$this->prefixInterceptors['{$methodName}'])) {
            (\$this->prefixInterceptors['{$methodName}'])();
        }
{$methodBody}    }

CODE;
    }

    private function generateMethodBody(
        string $methodName,
        string $argsList,
        bool $isVoid,
        string $failureVariable,
        string $returnVariable,
    ): string {
        return $isVoid
            ? $this->generateVoidMethodBody($methodName, $argsList, $failureVariable, $returnVariable)
            : $this->generateNonVoidMethodBody($methodName, $argsList, $failureVariable, $returnVariable);
    }

    private function generateVoidMethodBody(
        string $methodName,
        string $argsList,
        string $failureVariable,
        string $returnVariable,
    ): string {
        return <<<CODE
        {$failureVariable} = null;

        try {
            \$this->wrappedInstance->{$methodName}({$argsList});
        } catch (\\Throwable {$failureVariable}) {
            throw {$failureVariable};
        } finally {
            if (isset(\$this->suffixInterceptors['{$methodName}'])) {
                {$returnVariable} = null;
                (\$this->suffixInterceptors['{$methodName}'])(
                    null, \$this->wrappedInstance, null, func_get_args(), {$returnVariable}, {$failureVariable}
                );
            }
        }

CODE;
    }

    private function generateNonVoidMethodBody(
        string $methodName,
        string $argsList,
        string $failureVariable,
        string $returnVariable,
    ): string {
        return <<<CODE
        {$returnVariable} = null;
        {$failureVariable} = null;

        try {
            {$returnVariable} = \$this->wrappedInstance->{$methodName}({$argsList});
        } catch (\\Throwable {$failureVariable}) {
            throw {$failureVariable};
        } finally {
            if (isset(\$this->suffixInterceptors['{$methodName}'])) {
                (\$this->suffixInterceptors['{$methodName}'])(
                    null, \$this->wrappedInstance, null, func_get_args(), {$returnVariable}, {$failureVariable}
                );
            }
        }

        // Handle fluent interfaces: if the wrapped instance returns itself, return the proxy
        if ({$returnVariable} === \$this->wrappedInstance) {
            return \$this;
        }

        return {$returnVariable};

CODE;
    }

    /**
     * @param list<string> $parameterNames
     */
    private static function getLocalVariable(string $name, array $parameterNames): string
    {
        while (in_array($name, $parameterNames, true)) {
            $name .= '_';
        }

        return '$' . $name;
    }

    // Method parameter handling

    /**
     * @return array{0: string, 1: string}
     */
    private function buildMethodParameters(ReflectionMethod $method): array
    {
        $params = [];
        $args = [];

        foreach ($method->getParameters() as $param) {
            $params[] = $this->buildParameterSignature($param);
            $argsList = ($param->isVariadic() ? '...' : '') . '$' . $param->getName();
            $args[] = $argsList;
        }

        return [implode(', ', $params), implode(', ', $args)];
    }

    private function buildParameterSignature(\ReflectionParameter $param): string
    {
        $paramStr = $this->getParameterTypeHint($param);
        $paramStr .= $this->getParameterModifiers($param);
        $paramStr .= '$' . $param->getName();
        $paramStr .= $this->getParameterDefaultValue($param);

        return $paramStr;
    }

    private function getParameterTypeHint(\ReflectionParameter $param): string
    {
        return $param->hasType() ? $this->formatReflectionType($param->getType()) . ' ' : '';
    }

    private function getParameterModifiers(\ReflectionParameter $param): string
    {
        $reference = $param->isPassedByReference() ? '&' : '';
        $variadic = $param->isVariadic() ? '...' : '';

        return $reference . $variadic;
    }

    private function getParameterDefaultValue(\ReflectionParameter $param): string
    {
        return $param->isOptional() && !$param->isVariadic()
            ? $this->getDefaultValueString($param)
            : '';
    }

    private function getDefaultValueString(\ReflectionParameter $param): string
    {
        $result = '';

        if ($param->isDefaultValueAvailable()) {
            /** @var mixed $defaultValue */
            $defaultValue = $param->getDefaultValue();
            $result = ' = ' . var_export($defaultValue, true);
        }

        return $result;
    }

    // Return type handling

    /**
     * @return array{0: string, 1: bool}
     */
    private function getMethodReturnType(ReflectionMethod $method): array
    {
        $returnType = '';
        $isVoid = false;

        if ($method->hasReturnType()) {
            $type = $method->getReturnType();
            $typeString = $this->formatReflectionType($type);
            $returnType = ': ' . $typeString;
            // `never` methods throw or exit and never return normally; treat as void so the
            // proxy body contains no `return` statement (which would be a PHP fatal error).
            $isVoid = $typeString === 'void' || $typeString === 'never';
        }

        return [$returnType, $isVoid];
    }

    // Method filtering

    /**
     * @param ReflectionClass<object> $class
     *
     * @return array<ReflectionMethod>
     */
    private function getProxyableMethods(ReflectionClass $class): array
    {
        return array_filter(
            $class->getMethods(ReflectionMethod::IS_PUBLIC),
            fn (ReflectionMethod $method): bool => $this->isProxyableMethod($method),
        );
    }

    private function isProxyableMethod(ReflectionMethod $method): bool
    {
        return !$method->isStatic()
            && !$method->isFinal()
            && !$method->isConstructor()
            && !$method->isDestructor();
    }

    private function formatReflectionType(ReflectionType|null $type): string
    {
        $formattedType = '';

        if ($type instanceof ReflectionNamedType) {
            $formattedType = $this->formatNamedType($type);
        } elseif ($type instanceof ReflectionUnionType) {
            $formattedType = implode('|', array_map(
                fn (ReflectionType $nestedType): string => $this->formatReflectionType($nestedType),
                $type->getTypes(),
            ));
        } elseif ($type instanceof ReflectionIntersectionType) {
            $formattedType = implode('&', array_map(
                fn (ReflectionType $nestedType): string => $this->formatReflectionType($nestedType),
                $type->getTypes(),
            ));
        }

        return $formattedType;
    }

    private function formatNamedType(ReflectionNamedType $type): string
    {
        $typeName = $type->getName();

        if ($type->allowsNull() && $typeName !== 'mixed' && $typeName !== 'null') {
            return '?' . $typeName;
        }

        return $typeName;
    }
}
