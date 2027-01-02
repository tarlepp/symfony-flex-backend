<?php
declare(strict_types = 1);

// phpcs:ignoreFile
namespace DoctrineMigrations;

use Doctrine\DBAL\Platforms\AbstractMySQLPlatform;
use Doctrine\DBAL\Schema\Schema;
use Doctrine\Migrations\AbstractMigration;
use Override;

/**
 * Replace plain text API key tokens with their SHA-256 hashes, and add expiration for API keys.
 *
 * Existing tokens continue to work, but those cannot be read from the database after this. Do not create or change API
 * keys while this is running, MariaDB cannot roll back schema changes if this fails in the middle.
 */
final class Version20270102120000 extends AbstractMigration
{
    /**
     * @noinspection PhpMissingParentCallCommonInspection
     */
    #[Override]
    public function getDescription(): string
    {
        return 'Store only hashes of API key tokens and add expiration for API keys';
    }

    #[Override]
    public function up(Schema $schema): void
    {
        $this->abortIf(
            !$this->connection->getDatabasePlatform() instanceof AbstractMySQLPlatform,
            'Migration can only be executed safely on \'mysql\'.'
        );

        $this->addSql('ALTER TABLE api_key ADD token_hash VARCHAR(64) DEFAULT NULL, ADD expires_at DATETIME DEFAULT NULL');
        $this->addSql('UPDATE api_key SET token_hash = SHA2(token, 256)');
        $this->addSql('DROP INDEX uq_token ON api_key');
        $this->addSql(
            'ALTER TABLE api_key ' .
            'DROP token, ' .
            "CHANGE token_hash token_hash VARCHAR(64) NOT NULL COMMENT 'SHA-256 hash of the API key token'"
        );
        $this->addSql('CREATE UNIQUE INDEX uq_token_hash ON api_key (token_hash)');
    }

    /**
     * @noinspection PhpMissingParentCallCommonInspection
     */
    #[Override]
    public function down(Schema $schema): void
    {
        $this->throwIrreversibleMigrationException('Original API key tokens cannot be restored from their hashes.');
    }
}
