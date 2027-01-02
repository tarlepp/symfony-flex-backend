<?php
declare(strict_types = 1);

/**
 * /src/Command/ApiKey/ListApiKeysCommand.php
 */

namespace App\Command\ApiKey;

use App\Entity\ApiKey;
use App\Entity\UserGroup;
use App\Form\DataTransformer\ExpiresAtTransformer;
use App\Resource\ApiKeyResource;
use App\Security\RolesService;
use Closure;
use Override;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;
use Symfony\Component\Console\Style\SymfonyStyle;
use Throwable;
use function array_map;
use function implode;
use function sprintf;

#[AsCommand(
    name: self::NAME,
    description: 'Console command to list API keys',
)]
class ListApiKeysCommand extends Command
{
    final public const string NAME = 'api-key:list';

    public function __construct(
        private readonly ApiKeyResource $apiKeyResource,
        private readonly RolesService $rolesService,
    ) {
        parent::__construct();
    }

    /**
     * @noinspection PhpMissingParentCallCommonInspection
     *
     * @throws Throwable
     */
    #[Override]
    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        $io = new SymfonyStyle($input, $output);
        $io->write("\033\143");

        $headers = [
            'Id',
            'Description',
            'Expires at (UTC)',
            'Groups',
            'Roles (inherited)',
        ];

        $io->title('Current API keys');
        $io->table($headers, $this->getRows());

        return 0;
    }

    /**
     * Getter method for formatted API key rows for console table.
     *
     * @return array<array-key, array<int, string>>
     *
     * @throws Throwable
     */
    private function getRows(): array
    {
        return array_map(
            $this->getFormatterApiKey(),
            $this->apiKeyResource->find(orderBy: [
                'description' => 'ASC',
            ]),
        );
    }

    /**
     * Getter method for API key formatter closure. This closure will format
     * single ApiKey entity for console table.
     *
     * @return Closure(ApiKey): array<int, string>
     */
    private function getFormatterApiKey(): Closure
    {
        $userGroupFormatter = static fn (UserGroup $userGroup): string => sprintf(
            '%s (%s)',
            $userGroup->getName(),
            $userGroup->getRole()
                ->getId(),
        );

        return fn (ApiKey $apiToken): array => [
            $apiToken->getId(),
            $apiToken->getDescription(),
            new ExpiresAtTransformer()->transform($apiToken->getExpiresAt())
                . ($apiToken->hasExpired() ? ' (expired)' : ''),
            implode(",\n", array_map($userGroupFormatter, $apiToken->getUserGroups()->toArray())),
            implode(",\n", $this->rolesService->getInheritedRoles($apiToken->getRoles())),
        ];
    }
}
