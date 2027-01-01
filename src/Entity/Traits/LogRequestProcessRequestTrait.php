<?php
declare(strict_types = 1);

/**
 * /src/Entity/Traits/LogRequestProcessRequestTrait.php
 */

namespace App\Entity\Traits;

use App\Utils\JSON;
use App\Utils\SensitiveDataMasker;
use Doctrine\DBAL\Types\Types;
use Doctrine\ORM\Mapping as ORM;
use JsonException;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\Serializer\Attribute\Groups;
use function basename;
use function explode;
use function is_array;
use function parse_str;
use function str_contains;

/**
 * @method array<int, string> getSensitiveProperties();
 */
trait LogRequestProcessRequestTrait
{
    /**
     * @var array<string, array<int, string|null>>|array<int, string|null>
     */
    #[ORM\Column(
        name: 'headers',
        type: Types::JSON,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.headers',
    ])]
    private array $headers = [];

    #[ORM\Column(
        name: 'method',
        type: Types::STRING,
        length: 255,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.method',
    ])]
    private string $method = '';

    #[ORM\Column(
        name: 'scheme',
        type: Types::STRING,
        length: 5,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.scheme',
    ])]
    private string $scheme = '';

    #[ORM\Column(
        name: 'base_path',
        type: Types::STRING,
        length: 255,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.basePath',
    ])]
    private string $basePath = '';

    #[ORM\Column(
        name: 'script',
        type: Types::STRING,
        length: 255,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.script',
    ])]
    private string $script = '';

    #[ORM\Column(
        name: 'path',
        type: Types::STRING,
        length: 255,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.path',
    ])]
    private string $path = '';

    #[ORM\Column(
        name: 'query_string',
        type: Types::TEXT,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.queryString',
    ])]
    private string $queryString = '';

    #[ORM\Column(
        name: 'uri',
        type: Types::TEXT,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.uri',
    ])]
    private string $uri = '';

    #[ORM\Column(
        name: 'controller',
        type: Types::STRING,
        length: 255,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.controller',
    ])]
    private string $controller = '';

    #[ORM\Column(
        name: 'content_type',
        type: Types::STRING,
        length: 255,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.contentType',
    ])]
    private string $contentType = '';

    #[ORM\Column(
        name: 'content_type_short',
        type: Types::STRING,
        length: 255,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.contentTypeShort',
    ])]
    private string $contentTypeShort = '';

    #[ORM\Column(
        name: 'is_xml_http_request',
        type: Types::BOOLEAN,
        nullable: false,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.isXmlHttpRequest',
    ])]
    private bool $xmlHttpRequest = false;

    #[ORM\Column(
        name: 'action',
        type: Types::STRING,
        length: 255,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.action',
    ])]
    private string $action = '';

    #[ORM\Column(
        name: 'content',
        type: Types::TEXT,
        nullable: true,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.content',
    ])]
    private string $content = '';

    /**
     * @var array<array-key, mixed>
     */
    #[ORM\Column(
        name: 'parameters',
        type: Types::JSON,
    )]
    #[Groups([
        'LogRequest',
        'LogRequest.parameters',
    ])]
    private array $parameters = [];

    public function getUri(): string
    {
        return $this->uri;
    }

    public function getMethod(): string
    {
        return $this->method;
    }

    public function getScheme(): string
    {
        return $this->scheme;
    }

    public function getBasePath(): string
    {
        return $this->basePath;
    }

    public function getQueryString(): ?string
    {
        return $this->queryString;
    }

    /**
     * @return array<int|string, array<int, string|null>|string|null>
     */
    public function getHeaders(): array
    {
        return $this->headers;
    }

    /**
     * @return array<array-key, mixed>
     */
    public function getParameters(): array
    {
        return $this->parameters;
    }

    public function isXmlHttpRequest(): bool
    {
        return $this->xmlHttpRequest;
    }

    public function getController(): ?string
    {
        return $this->controller;
    }

    public function getAction(): ?string
    {
        return $this->action;
    }

    public function getPath(): ?string
    {
        return $this->path;
    }

    public function getScript(): string
    {
        return $this->script;
    }

    public function getContent(): string
    {
        return $this->content;
    }

    public function getContentType(): ?string
    {
        return $this->contentType;
    }

    public function getContentTypeShort(): ?string
    {
        return $this->contentTypeShort;
    }

    protected function processRequest(Request $request): void
    {
        // All captured data must be cleaned from possible sensitive data before it's stored
        $masker = new SensitiveDataMasker($this->getSensitiveProperties());

        $this->processRequestBaseInfo($request, $masker);

        /** @var array<string, array<int, string|null>>|array<int, string|null> $headers */
        $headers = $masker->maskValues($request->headers->all());

        $this->headers = $headers;
        $this->parameters = $masker->maskValues($this->determineParameters($request, $masker));
        $this->action = $this->determineAction($request);
        $this->content = $masker->maskContent($request->getContent());
    }

    private function processRequestBaseInfo(Request $request, SensitiveDataMasker $masker): void
    {
        $this->method = $request->getRealMethod();
        $this->scheme = $request->getScheme();
        $this->basePath = $request->getBasePath();
        $this->script = '/' . basename($request->getScriptName());
        $this->path = $request->getPathInfo();
        $this->queryString = $masker->maskUrl($request->getRequestUri());
        // `Request::getUri` method reorders query string, and after that unencoded JSON cannot be masked reliably
        $this->uri = $request->getSchemeAndHttpHost() . $this->queryString;
        $this->controller = (string)$request->attributes->get('_controller', '');
        $this->contentType = (string)$request->getMimeType($request->getContentTypeFormat() ?? '');
        $this->contentTypeShort = (string)$request->getContentTypeFormat();
        $this->xmlHttpRequest = $request->isXmlHttpRequest();
    }

    private function determineAction(Request $request): string
    {
        $rawAction = (string)($request->query->get('_controller') ?? $request->request->get('_controller', ''));
        $rawAction = explode(str_contains($rawAction, '::') ? '::' : ':', $rawAction);

        return $rawAction[1] ?? '';
    }

    /**
     * Getter method to convert current request parameters to array.
     *
     * @return array<mixed>
     */
    private function determineParameters(Request $request, SensitiveDataMasker $masker): array
    {
        $rawContent = $request->getContent();

        // By default just get whole parameter bag
        if ($rawContent === '') {
            return $request->request->all();
        }

        $output = [];

        // First try to convert content to array from JSON
        try {
            /** @var mixed $data */
            $data = JSON::decode($rawContent, true);

            if (is_array($data)) {
                $output = $data;
            }
        } catch (JsonException) {
            // Malformed JSON cannot be parsed, and form data must be masked first as names can also contain secrets
            if (SensitiveDataMasker::isFormData($rawContent)) {
                parse_str($masker->maskContent($rawContent), $output);
            }
        }

        return $output;
    }
}
