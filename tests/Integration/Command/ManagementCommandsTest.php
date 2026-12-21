<?php
declare(strict_types = 1);

/**
 * /tests/Integration/Command/ManagementCommandsTest.php
 */

namespace App\Tests\Integration\Command;

use App\Enum\Role as RoleEnum;
use App\Resource\ApiKeyResource;
use App\Resource\UserGroupResource;
use App\Resource\UserResource;
use App\Tests\DataFixtures\ORM\LoadUserGroupData;
use Matthias\SymfonyConsoleForm\Console\Helper\FormHelper;
use PHPUnit\Framework\Attributes\TestDox;
use PHPUnit\Framework\Attributes\TestWith;
use Symfony\Bundle\FrameworkBundle\Console\Application;
use Symfony\Bundle\FrameworkBundle\Test\KernelTestCase;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Helper\HelperSet;
use Symfony\Component\Console\Tester\CommandTester;
use Throwable;
use function bin2hex;
use function random_bytes;

final class ManagementCommandsTest extends KernelTestCase
{
    /**
     * @throws Throwable
     */
    #[TestWith(['user:management', 'List users', 'Current users', 'john-root'])]
    #[TestWith(['user:management', 'List user groups', 'Current user groups', 'Normal users'])]
    #[TestWith(['api-key:management', 'List API keys', 'Current API keys', 'ApiKey Description: root'])]
    public function testManagementCommandDispatchesSelectedListCommand(
        string $commandName,
        string $choice,
        string $expectedTitle,
        string $expectedRow,
    ): void {
        $application = new Application(self::bootKernel());
        $tester = new CommandTester($application->find($commandName));
        $tester->setInputs([$choice, 'Exit']);

        self::assertSame(Command::SUCCESS, $tester->execute([], [
            'interactive' => true,
        ]));
        self::assertStringContainsString($expectedTitle, $tester->getDisplay());
        self::assertStringContainsString($expectedRow, $tester->getDisplay());
        self::assertStringContainsString('Have a nice day', $tester->getDisplay());
    }

    /**
     * @throws Throwable
     */
    public function testUserManagementCommandsAreRegistered(): void
    {
        $application = new Application(self::bootKernel());

        foreach (
            [
                'user:list',
                'user:list-groups',
                'user:create',
                'user:create-group',
                'user:create-roles',
                'user:edit',
                'user:edit-group',
                'user:remove',
                'user:remove-group',
            ] as $commandName
        ) {
            self::assertSame($commandName, $application->find($commandName)->getName());
        }
    }

    /**
     * @throws Throwable
     */
    public function testApiKeyManagementCommandsAreRegistered(): void
    {
        $application = new Application(self::bootKernel());

        foreach (
            [
                'api-key:list',
                'api-key:create',
                'api-key:edit',
                'api-key:change-token',
                'api-key:remove',
            ] as $commandName
        ) {
            self::assertSame($commandName, $application->find($commandName)->getName());
        }
    }

    /**
     * @throws Throwable
     */
    public function testCreateRolesCommandIsSafeToRerun(): void
    {
        $application = new Application(self::bootKernel());
        $tester = new CommandTester($application->find('user:create-roles'));

        self::assertSame(Command::SUCCESS, $tester->execute([], [
            'interactive' => false,
        ]));
        self::assertStringNotContainsString('Created total of', $tester->getDisplay());
    }

    /**
     * @throws Throwable
     */
    public function testCreateApiKeyCommandAcceptsNonInteractiveInput(): void
    {
        $application = new Application(self::bootKernel());
        $command = $application->find('api-key:create');
        self::addFormHelper($command);
        $tester = new CommandTester($command);
        $description = 'Command test API key ' . bin2hex(random_bytes(5));

        try {
            self::assertSame(Command::SUCCESS, $tester->execute([
                '--description' => $description,
            ], [
                'interactive' => false,
            ]));

            $apiKeys = self::getContainer()->get(ApiKeyResource::class);
            $createdKeys = $apiKeys->find([
                'description' => $description,
            ]);
            self::assertCount(1, $createdKeys);

            $apiKey = $createdKeys[0];
            $id = $apiKey->getId();
            $originalToken = $apiKey->getToken();
            $changeTokenCommand = $application->find('api-key:change-token');
            $changeTokenTester = new CommandTester($changeTokenCommand);
            $changeTokenTester->setInputs([$id, 'yes']);

            self::assertSame(Command::SUCCESS, $changeTokenTester->execute([], [
                'interactive' => true,
            ]));
            self::assertNotSame($originalToken, $apiKeys->findOne($id, false)?->getToken());

            $removeCommand = $application->find('api-key:remove');
            $removeTester = new CommandTester($removeCommand);
            $removeTester->setInputs([$id, 'yes']);

            self::assertSame(Command::SUCCESS, $removeTester->execute([], [
                'interactive' => true,
            ]));
            self::assertNull($apiKeys->findOne($id, false));
        } finally {
            $apiKeys = self::getContainer()->get(ApiKeyResource::class);

            foreach (
                $apiKeys->find([
                    'description' => $description,
                ]) as $apiKey
            ) {
                $apiKeys->delete($apiKey->getId());
            }
        }
    }

    /**
     * @throws Throwable
     */
    #[TestWith(['user:edit', 'user'])]
    #[TestWith(['user:remove', 'user'])]
    #[TestWith(['user:edit-group', 'group'])]
    #[TestWith(['user:remove-group', 'group'])]
    #[TestWith(['api-key:edit', 'api-key'])]
    #[TestWith(['api-key:change-token', 'api-key'])]
    #[TestWith(['api-key:remove', 'api-key'])]
    public function testEntityManagementCommandsAllowCancellation(string $commandName, string $entityType): void
    {
        $kernel = self::bootKernel();

        $id = match ($entityType) {
            'user' => self::getContainer()->get(UserResource::class)->find()[0]->getId(),
            'group' => self::getContainer()->get(UserGroupResource::class)->find()[0]->getId(),
            'api-key' => self::getContainer()->get(ApiKeyResource::class)->find()[0]->getId(),
        };

        $application = new Application($kernel);
        $tester = new CommandTester($application->find($commandName));
        $tester->setInputs([$id, 'no', 'Exit']);

        self::assertSame(Command::SUCCESS, $tester->execute([], [
            'interactive' => true,
        ]));
        self::assertStringContainsString('Nothing changed', $tester->getDisplay());
    }

    /**
     * @throws Throwable
     */
    public function testCreateUserGroupCommandAcceptsNonInteractiveInput(): void
    {
        $application = new Application(self::bootKernel());
        $command = $application->find('user:create-group');
        self::addFormHelper($command);
        $tester = new CommandTester($command);

        $groupName = 'Command test group ' . bin2hex(random_bytes(5));

        try {
            self::assertSame(Command::SUCCESS, $tester->execute([
                '--name' => $groupName,
                '--role' => RoleEnum::USER->value,
            ], [
                'interactive' => false,
            ]));

            $userGroups = self::getContainer()->get(UserGroupResource::class);
            $createdGroups = $userGroups->find([
                'name' => $groupName,
            ]);
            self::assertCount(1, $createdGroups);

            $id = $createdGroups[0]->getId();
            $removeCommand = $application->find('user:remove-group');
            $removeTester = new CommandTester($removeCommand);
            $removeTester->setInputs([$id, 'yes']);

            self::assertSame(Command::SUCCESS, $removeTester->execute([], [
                'interactive' => true,
            ]));
            self::assertNull($userGroups->findOne($id, false));
        } finally {
            $userGroups = self::getContainer()->get(UserGroupResource::class);

            foreach (
                $userGroups->find([
                    'name' => $groupName,
                ]) as $userGroup
            ) {
                $userGroups->delete($userGroup->getId());
            }
        }
    }

    /**
     * @param list<string> $roleInputs
     *
     * @throws Throwable
     */
    #[TestDox('Editing a user group persists the chosen name and role')]
    #[TestWith([false, [''], 'ROLE_USER', false], 'accept existing name and role')]
    #[TestWith([true, ['ROLE_ADMIN'], 'ROLE_ADMIN', false], 'change name and role')]
    #[TestWith([false, ['ROLE_INVALID', 'ROLE_ADMIN'], 'ROLE_ADMIN', true], 'reject invalid role and retry')]
    public function testEditUserGroupCommandPreservesOrChangesRole(
        bool $changeName,
        array $roleInputs,
        string $expectedRole,
        bool $expectInvalidChoice,
    ): void {
        $application = new Application(self::bootKernel());
        $create = $application->find('user:create-group');

        self::addFormHelper($create);

        $groupName = 'Command test group ' . bin2hex(random_bytes(5));
        $updatedName = $groupName . ' updated';
        $userGroups = self::getContainer()->get(UserGroupResource::class);
        $id = null;

        try {
            $createTester = new CommandTester($create);

            self::assertSame(Command::SUCCESS, $createTester->execute([
                '--name' => $groupName,
                '--role' => RoleEnum::USER->value,
            ], [
                'interactive' => false,
            ]));

            $createdGroups = $userGroups->find([
                'name' => $groupName,
            ]);

            self::assertCount(1, $createdGroups);

            $id = $createdGroups[0]->getId();
            $edit = $application->find('user:edit-group');

            self::addFormHelper($edit);

            $editTester = new CommandTester($edit);
            $editTester->setInputs([$id, 'yes', $changeName ? $updatedName : '', ...$roleInputs]);

            self::assertSame(Command::SUCCESS, $editTester->execute([], [
                'interactive' => true,
            ]));
            self::assertStringContainsString('User group updated', $editTester->getDisplay());

            if ($expectInvalidChoice) {
                self::assertStringContainsString('ROLE_INVALID', $editTester->getDisplay());
            }

            $userGroups->getRepository()->getEntityManager()->clear();
            $updated = $userGroups->findOne($id, false);

            self::assertNotNull($updated);
            self::assertSame($changeName ? $updatedName : $groupName, $updated->getName());
            self::assertSame($expectedRole, $updated->getRole()->getId());
        } finally {
            if ($id !== null && $userGroups->findOne($id, false) !== null) {
                $userGroups->delete($id);
            }
        }
    }

    /**
     * @throws Throwable
     */
    public function testCreateUserCommandAcceptsInteractiveInput(): void
    {
        $application = new Application(self::bootKernel());
        $command = $application->find('user:create');
        self::addFormHelper($command);
        $tester = new CommandTester($command);
        $username = 'command-test-' . bin2hex(random_bytes(5));

        $tester->setInputs([
            $username,
            'Command',
            'Test',
            $username . '@test.com',
            'command-test-password',
            'command-test-password',
            'en',
            'en',
            'Europe/Helsinki',
            LoadUserGroupData::$uuids['Role-user'],
        ]);

        try {
            self::assertSame(Command::SUCCESS, $tester->execute([], [
                'interactive' => true,
            ]));
            self::assertStringContainsString('User created', $tester->getDisplay());
            $users = self::getContainer()->get(UserResource::class);
            $createdUsers = $users->find([
                'username' => $username,
            ]);
            self::assertCount(1, $createdUsers);

            $id = $createdUsers[0]->getId();
            $removeCommand = $application->find('user:remove');
            $removeTester = new CommandTester($removeCommand);
            $removeTester->setInputs([$id, 'yes']);

            self::assertSame(Command::SUCCESS, $removeTester->execute([], [
                'interactive' => true,
            ]));
            self::assertNull($users->findOne($id, false));
        } finally {
            $users = self::getContainer()->get(UserResource::class);

            foreach (
                $users->find([
                    'username' => $username,
                ]) as $user
            ) {
                $users->delete($user->getId());
            }
        }
    }

    private static function addFormHelper(Command $command): void
    {
        $helperSet = $command->getHelperSet();
        self::assertInstanceOf(HelperSet::class, $helperSet);

        /** @psalm-var FormHelper $formHelper */
        $formHelper = self::getContainer()->get('matthias_symfony_console_form.form_helper');
        $helperSet->set($formHelper);
    }
}
