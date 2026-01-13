# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A Python CLI tool for complete email server migrations from Zimbra 8.x to Mailcow Dockerized. Migrates domains, accounts (with password hashes), aliases, distribution lists, mail content, and mail forwarding rules via SSH to Zimbra and REST API to Mailcow, with SQLite-based state tracking for resumability.

## Running the Tool

### Initial Setup
```bash
# Install dependencies
pip install -r requirements.txt

# Copy and configure settings
cp config.yaml.example config.yaml
cp .env.example .env
# Edit both files with your Zimbra SSH credentials and Mailcow API details

# Initialize database
python -m migrator --init-db
```

### Testing Connections
```bash
# Test Zimbra SSH and zmprov access
python -m migrator --config config.yaml --test-zimbra

# Test Mailcow API
python -m migrator --config config.yaml --test-mailcow
```

### Migration Execution
```bash
# Full migration (domains → accounts → distribution lists → mail)
python -m migrator --config config.yaml

# Dry run (no changes, just logs what would happen)
python -m migrator --config config.yaml --dry-run

# Specific phases only
python -m migrator --config config.yaml --domains-only
python -m migrator --config config.yaml --accounts-only
python -m migrator --config config.yaml --distribution-lists-only
python -m migrator --config config.yaml --mail-only

# Single account or domain
python -m migrator --config config.yaml --account user@example.com
python -m migrator --config config.yaml --domain example.com

# Batch from file (one email per line)
python -m migrator --config config.yaml --accounts-from-file accounts.txt

# Override mail sync threshold (skip mailboxes with >N messages)
python -m migrator --config config.yaml --mail-sync-threshold 50000

# Pipeline mode (start mail sync as accounts are created)
python -m migrator --config config.yaml --pipeline-mode

# Check status and generate reports
python -m migrator --status
python -m migrator --report
```

### Development and Debugging
```bash
# Verbose logging (DEBUG level)
python -m migrator --config config.yaml --verbose

# Check logs
tail -f logs/migration.log

# Inspect database state
sqlite3 data/migration.db "SELECT * FROM domains;"
sqlite3 data/migration.db "SELECT * FROM accounts WHERE status='failed';"
```

## Architecture

The tool uses a **layered adapter pattern with orchestration**:

### Core Components

**CLI Layer** (`migrator/cli.py`, `migrator/__main__.py`)
- Entry point via `python -m migrator`
- Parses arguments and routes to command modules in `migrator/commands/`

**Command Layer** (`migrator/commands/`)
- `init.py` - Database initialization
- `test.py` - Connection testing
- `status.py` - Status reports and statistics
- `migrate.py` - Main migration execution logic

**Orchestration Layer** (`migrator/sync/orchestrator.py`)
- `MigrationOrchestrator` coordinates full migration workflow
- Manages phase sequencing: discovery → domains → accounts → distribution lists → mail
- Handles pipeline mode for parallel account creation and mail sync

**Sync Layer** (`migrator/sync/`)
- `domain_sync.py` - Domain migration
- `account_sync.py` - Account creation with password hashes and aliases
- `distribution_list_sync.py` - Distribution list → alias migration
- `mail_sync.py` - Mail content sync via imapsync

**Adapter Layer**
- Source: `migrator/sources/base.py` (abstract), `migrator/sources/zimbra.py` (SSH + zmprov)
- Destination: `migrator/destinations/base.py` (abstract), `migrator/destinations/mailcow.py` (REST API)

**State Layer** (`migrator/db/`)
- `schema.py` - SQLite table definitions (domains, accounts, aliases, distribution_lists, mail_jobs, migration_runs)
- `state_manager.py` - StateManager class for CRUD operations and progress tracking

**Configuration Layer** (`migrator/config/`)
- `loader.py` - ConfigLoader parses YAML + environment variables
- `validator.py` - Validation functions for config structure

**Utilities** (`migrator/utils/`)
- `logging.py` - Rotating file logs + console output with colorama
- `ssh.py` - Paramiko SSH connection management
- `retry.py` - Tenacity-based retry decorators
- `validators.py` - Email and domain validation

### Data Flow

1. User runs `python -m migrator --config config.yaml`
2. `__main__.py` → `cli.py` parses args → routes to command (e.g., `MigrateCommand.execute()`)
3. ConfigLoader loads `config.yaml` + `.env` → validates → returns config dict
4. StateManager connects to SQLite database at `data/migration.db`
5. Adapters instantiated: ZimbraSource (SSH to Zimbra), MailcowDestination (API to Mailcow)
6. MigrationOrchestrator runs phases:
   - **Discovery**: `zimbra.get_all_domains()` → store in state DB
   - **Domain Sync**: DomainSync reads pending domains → `mailcow.create_domain()` → update state
   - **Account Sync**: AccountSync discovers accounts → creates in Mailcow with password hashes → creates aliases
   - **Distribution List Sync**: DistributionListSync creates multi-recipient aliases
   - **Mail Sync**: MailSync spawns imapsync processes for IMAP-to-IMAP transfer
7. Each operation updates SQLite atomically (status: pending → in_progress → completed/failed)
8. Resume capability: skip completed items, retry failed items (up to max_attempts)

## Key Implementation Details

### Password Hash Migration
- Zimbra stores hashes in userPassword attribute (SSHA/SSHA512)
- Tool extracts via `zmprov ga <account> userPassword`
- Mailcow accepts password hashes via API if hash format is supported
- Falls back to `MIGRATION_FALLBACK_PASSWORD` from .env if hash incompatible

### Alias Handling
- Zimbra aliases: `zimbraMailAlias` attribute on accounts → Mailcow aliases via `/api/v1/add/alias`
- Distribution lists: Zimbra `zimbraMailForwardingAddress` members → Mailcow multi-recipient aliases

### Mail Sync via imapsync
- Requires imapsync binary installed on system
- Command constructed in `mail_sync.py:_build_imapsync_command()`
- Uses admin impersonation (Zimbra admin user, Mailcow master user) to avoid needing individual passwords
- Options in config.yaml: `--nofoldersizes`, `--useheader Message-Id`, `--syncinternaldates`, etc.
- Threshold check: skip mailboxes with >100k messages by default (configurable)

### State Persistence
- SQLite at `data/migration.db` tracks all entities and their status
- Automatic backup before each run to `data/backups/`
- `migration_runs` table logs each execution with config snapshot
- Resume works by querying state for pending/failed items

### Error Handling
- Custom exceptions in `migrator/exceptions.py` (ConfigurationError, MigrationException)
- Retry logic via tenacity with exponential backoff (configurable attempts/backoff in config.yaml)
- Failed items tracked in state DB with error messages and attempt count
- Orchestrator continues on individual failures, reports summary at end

## Configuration

**Critical files:**
- `config.yaml` - Zimbra SSH, Mailcow API, migration settings, imapsync options
- `.env` - Credentials (SSH password, API key, admin passwords)

**Key config sections:**
- `zimbra.ssh` - SSH connection to Zimbra server
- `zimbra.imap` - IMAP settings with admin_user for imapsync
- `mailcow.api` - REST API URL and key
- `mailcow.imap` - Dovecot master_user for imapsync
- `migration.concurrent` - Parallelism for accounts and mail sync
- `migration.retry` - Retry attempts and backoff
- `migration.mail_sync.max_messages_threshold` - Skip large mailboxes
- `migration.filters` - exclude_domains, exclude_accounts (supports wildcards)

## Adding New Features

### New Source System
1. Create `migrator/sources/newsystem.py` inheriting from `SourceAdapter` base class
2. Implement abstract methods: `connect()`, `disconnect()`, `get_all_domains()`, `get_domain_details()`, `get_accounts()`, `get_account_details()`
3. Update CLI to accept new source type

### New Destination System
1. Create `migrator/destinations/newsystem.py` inheriting from `DestinationAdapter`
2. Implement: `create_domain()`, `create_account()`, `create_alias()`, etc.
3. Update CLI routing

### New Sync Phase
1. Create `migrator/sync/newphase_sync.py` with sync module class
2. Add phase to `MigrationOrchestrator.run()` workflow
3. Add database tables in `migrator/db/schema.py` if needed
4. Add StateManager methods for new entity type

### New CLI Command
1. Create module in `migrator/commands/newcommand.py`
2. Add argument to `cli.py:create_parser()`
3. Add routing in `cli.py:main()`

## Common Patterns

**Adapter Pattern**: Source and destination systems abstracted behind interfaces. ZimbraSource extracts via SSH/zmprov, MailcowDestination creates via REST API.

**State Machine**: Entities transition through states: pending → in_progress → completed/failed. StateManager enforces atomicity.

**Retry with Backoff**: All external operations (SSH, API, imapsync) wrapped with tenacity retry decorators from `utils/retry.py`.

**Dry Run Mode**: Pass `dry_run=True` to skip actual create/modify operations. Logs actions that would be taken.

**Pipeline Mode**: Orchestrator can start mail sync as accounts are created (parallel pipeline) instead of waiting for all accounts first.

## Zimbra-Specific Knowledge

**zmprov commands used:**
- `getAllDomains` - List all domains
- `gd <domain>` - Get domain details
- `getAllAccounts <domain>` - List accounts in domain
- `ga <account>` - Get account details (including userPassword, zimbraMailAlias)
- `getAllDistributionLists <domain>` - List distribution lists
- `gdl <list>` - Get distribution list members

**Zimbra data extraction:**
- SSH into Zimbra server as zimbra user
- Execute `/opt/zimbra/bin/zmprov` commands
- Parse output (key-value pairs, multi-line attributes)
- Parsing logic in `migrator/sources/zimbra.py:_parse_zmprov_output()`

**Forwarder detection:**
- Check `zimbraMailForwardingAddress` attribute on accounts
- Future enhancement: migrate to Mailcow sieve rules via ManageSieve

## Known Issues and Limitations

- **imapsync dependency**: Must be installed separately (not in requirements.txt)
- **Large mailboxes**: Mail sync can be slow for accounts with >100k messages
- **Password hash compatibility**: Some Zimbra hash formats may not be supported by Mailcow
- **No rollback**: One-way migration only, no undo functionality
- **Calendar/Contacts**: Not migrated (email-only tool)
- **Sieve scripts**: Not yet automated (requires ManageSieve integration)

## Testing

**No automated tests currently exist** - `tests/` directory is empty.

**Manual testing workflow:**
1. Set up test Zimbra and Mailcow instances
2. Run with `--dry-run` first to validate
3. Test connection tests: `--test-zimbra`, `--test-mailcow`
4. Run phased migration: `--domains-only` → `--accounts-only` → `--mail-only`
5. Check logs in `logs/migration.log`
6. Inspect state: `python -m migrator --status`

## Project Planning

This project uses GSD (Getting Stuff Done) workflow with planning docs in `.planning/`:
- `PROJECT.md` - Project requirements and context
- `ROADMAP.md` - Phased implementation plan
- `STATE.md` - Current progress tracking
- `codebase/` - Architecture documentation (ARCHITECTURE.md, STRUCTURE.md, etc.)
- `phases/` - Per-phase planning and summaries

When working on planned features, consult these docs for context and approach.
