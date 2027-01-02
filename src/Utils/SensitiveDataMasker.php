<?php
declare(strict_types = 1);

/**
 * /src/Utils/SensitiveDataMasker.php
 */

namespace App\Utils;

use JsonException;
use stdClass;
use function array_map;
use function array_slice;
use function explode;
use function get_object_vars;
use function implode;
use function is_array;
use function is_string;
use function json_validate;
use function mb_strtolower;
use function preg_match;
use function preg_quote;
use function preg_replace;
use function str_replace;
use function strlen;
use function substr;
use function urldecode;
use function urlencode;
use const JSON_BIGINT_AS_STRING;
use const JSON_PRESERVE_ZERO_FRACTION;
use const JSON_UNESCAPED_SLASHES;
use const JSON_UNESCAPED_UNICODE;

/**
 * Masks values of configured property names from captured request data. Names
 * are compared case-insensitively to the end of the property name, for example
 * `token` matches also to `access_token` and `accessToken`.
 *
 * JSON and form data are masked by their structure. Malformed JSON can only be
 * masked on a best-effort basis, so there this prefers to mask too much.
 */
final readonly class SensitiveDataMasker
{
    public const string MASK = '*** REPLACED ***';

    /**
     * Rest of a nested name, for example `]` in `user[password]`.
     */
    private const string NESTED_NAME_SUFFIX = '(?:\s*+\]|\[\w*+\])*+';

    private const int JSON_OPTIONS = JSON_PRESERVE_ZERO_FRACTION | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE;

    /**
     * @var array<int, string>
     */
    private array $properties;

    /**
     * @param array<int, string> $properties
     */
    public function __construct(array $properties)
    {
        $this->properties = array_map(mb_strtolower(...), $properties);
    }

    /**
     * Method to check if content, which is not valid JSON, should be handled as URL-encoded form data. Name of the
     * first value must look like a form field name, or be URL-encoded JSON that is sent as a name.
     */
    public static function isFormData(string $content): bool
    {
        return preg_match('/^(?!\xEF\xBB\xBF)(?:(?!\[)[^{"\'<:=\s]+=|%(?:7B|5B|22))/i', $content) === 1;
    }

    /**
     * @param array<array-key, mixed> $values
     *
     * @return array<array-key, mixed>
     */
    public function maskValues(array $values): array
    {
        $output = [];

        /** @var mixed $value */
        foreach ($values as $key => $value) {
            // Name can also contain JSON, when client has sent JSON as form data
            $name = is_string($key) ? $this->maskText($key) : $key;

            /** @psalm-suppress MixedAssignment */
            $output[$name] = $this->isSensitive((string)$key) ? self::MASK : $this->maskValue($value);
        }

        return $output;
    }

    public function maskContent(string $content): string
    {
        if ($this->properties === []) {
            return $content;
        }

        try {
            return $this->maskJson($content);
        } catch (JsonException) {
            return self::isFormData($content) ? $this->maskPairs($content) : $this->maskMalformed($content);
        }
    }

    public function maskUrl(string $url): string
    {
        $parts = explode('?', $url, 2);

        return isset($parts[1]) ? $parts[0] . '?' . $this->maskPairs($parts[1]) : $url;
    }

    /**
     * Name can be nested one, for example `user[password]`, or it can have a misplaced separator before it.
     */
    private function isSensitive(string $name): bool
    {
        return $this->properties !== []
            && preg_match(
                '/' . $this->getPropertyPattern() . '\s*(?:[\[\];?]|\z)/',
                mb_strtolower($name),
            ) === 1;
    }

    private function maskValue(mixed $value): mixed
    {
        return match (true) {
            is_array($value) => $this->maskValues($value),
            $value instanceof stdClass => (object)$this->maskValues(get_object_vars($value)),
            is_string($value) => $this->maskText($value),
            default => $value,
        };
    }

    /**
     * Method to mask a single name or value, which can contain JSON, for example `where` parameter in generic REST
     * endpoints, or `name=value` pairs, for example URL with query string.
     */
    private function maskText(string $text): string
    {
        if ($this->properties === []) {
            return $text;
        }

        if (preg_match('/^\s*+"?\s*+(?:\{|\[\s*+(?:["{\[\d-]|true|false|null))/', $text) === 1) {
            return $this->maskContent($text);
        }

        if ($this->containsProperty($text)) {
            return $this->maskMalformed($text);
        }

        $pattern = '/(' . $this->getPropertyPattern() . self::NESTED_NAME_SUFFIX . '=).*/is';

        return preg_replace($pattern, '$1' . self::MASK, $text) ?? self::MASK;
    }

    /**
     * @throws JsonException
     */
    private function maskJson(string $content): string
    {
        /** @var mixed $data */
        $data = JSON::decode($content, options: JSON_BIGINT_AS_STRING);
        $masked = JSON::encode($this->maskValue($data), self::JSON_OPTIONS);

        // Keep original formatting when possible. Decoding drops duplicate keys, so those must be checked from content.
        return $masked === JSON::encode($data, self::JSON_OPTIONS) && !$this->containsProperty($content)
            ? $content
            : $masked;
    }

    /**
     * Method to check if content has a quoted property name, that is followed by a colon.
     */
    private function containsProperty(string $content): bool
    {
        return preg_match('/' . $this->getPropertyPattern() . '\\\\?["\']\s*+:/i', $content) !== 0;
    }

    /**
     * Method to mask URL-encoded `name=value` pairs, without changing any other pairs.
     */
    private function maskPairs(string $content): string
    {
        $output = [];
        $pairs = explode('&', $content);

        foreach ($pairs as $index => $pair) {
            $parts = explode('=', $pair, 2);
            $name = $parts[0];
            $value = $parts[1] ?? null;

            // JSON that is not URL-encoded can contain `&` characters, so it's not possible to trust rest of the pairs
            if ($this->isUnencodedJson($value ?? $name)) {
                $rest = implode('&', array_slice($pairs, $index));

                $output[] = $value === null
                    ? $this->maskPair($rest, null)
                    : $this->maskPair($name, substr($rest, strlen($name) + 1));

                break;
            }

            $output[] = $this->maskPair($name, $value);
        }

        return implode('&', $output);
    }

    private function maskPair(string $name, ?string $value): string
    {
        if ($value === null) {
            return $this->maskEncoded($name);
        }

        return $this->maskEncoded($name) . '='
            . ($this->isSensitive(urldecode($name)) ? self::MASK : $this->maskEncoded($value));
    }

    private function maskEncoded(string $text): string
    {
        $decoded = urldecode($text);
        $masked = $this->maskText($decoded);

        // Keep the mask itself readable, so that it's easy to see from the logs that something was replaced
        return $masked === $decoded
            ? $text
            : str_replace(urlencode(self::MASK), self::MASK, urlencode($masked));
    }

    /**
     * URL-encoded data doesn't contain quotes, so those are a sign of JSON that is not encoded.
     */
    private function isUnencodedJson(string $text): bool
    {
        return preg_match('/^[\s+]*+[{\[]|"/', $text) === 1 && !json_validate(urldecode($text));
    }

    /**
     * Malformed content doesn't have reliable value boundaries. Because of that everything from the property name to
     * the next quoted property name, or to the end of the content, is masked.
     */
    private function maskMalformed(string $content): string
    {
        $pattern = '/(' . $this->getPropertyPattern() . self::NESTED_NAME_SUFFIX . '(?:\\\\?["\']|(?=\s*[:=])))'
            . '\s*[:=,]?\s*+(?:[\[{].*+|.*?)(?=,\s*["\'][^"\']*+["\']\s*:|\z)/is';

        // Never fall back to the original content if matching fails
        return preg_replace($pattern, '$1:"' . self::MASK . '"', $content) ?? self::MASK;
    }

    private function getPropertyPattern(): string
    {
        $names = array_map(static fn (string $property): string => preg_quote($property, '/'), $this->properties);

        return '(?:' . implode('|', $names) . ')';
    }
}
