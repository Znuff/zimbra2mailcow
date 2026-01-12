# Architecture

**Analysis Date:** 2026-01-13

## Pattern Overview

**Overall:** CLI Application with Adapter Pattern and Orchestrator

**Key Characteristics:**
- Single executable Python package
- Stateful migration with resume capability
- Adapter pattern for source/destination abstraction
- Orchestrator coordinates migration phases
- SQLite for persistent state tracking

## Layers

**CLI Layer:**
- Purpose: Parse command-line arguments and route to appropriate operations
- Contains: Argument parsing, command handlers, user output formatting
- Location: `migrator/cli.py`, `migrator/__main__.py`
- Depends on: All other layers (orchestrator, config, state manager)
- Used by: User via `python -m migrator` command

**Orchestration Layer:**
- Purpose: Coordinate multi-phase migration workflow
- Contains: MigrationOrchestrator class
- Location: `migrator/sync/orchestrator.py`
- Depends on: Sync modules, adapters, state manager
- Used by: CLI layer

**Sync Layer:**
- Purpose: Execute specific migration phases (domains, accounts, mail)
- Contains: DomainSync, AccountSync, DistributionListSync, MailSync classes
- Location: `migrator/sync/domain_sync.py`, `migrator/sync/account_sync.py`, `migrator/sync/distribution_list_sync.py`, `migrator/sync/mail_sync.py`
- Depends on: Source/destination adapters, state manager
- Used by: Orchestration layer

**Adapter Layer:**
- Purpose: Abstract source and destination systems behind common interfaces
- Contains: SourceAdapter (base), ZimbraSource; DestinationAdapter (base), MailcowDestination
- Location: `migrator/sources/base.py`, `migrator/sources/zimbra.py`, `migrator/destinations/base.py`, `migrator/destinations/mailcow.py`
- Depends on: External systems (Zimbra SSH, Mailcow API), utility modules
- Used by: Sync layer

**State Management Layer:**
- Purpose: Track migration progress and enable resume capability
- Contains: StateManager, database schema
- Location: `migrator/db/state_manager.py`, `migrator/db/schema.py`
- Depends on: SQLite database
- Used by: All sync modules and orchestrator

**Configuration Layer:**
- Purpose: Load and validate configuration from files
- Contains: ConfigLoader, configuration validation
- Location: `migrator/config/loader.py`, `migrator/config/validator.py`
- Depends on: YAML parsing, environment variables
- Used by: CLI layer (initializes all other components)

**Utility Layer:**
- Purpose: Shared helpers and cross-cutting concerns
- Contains: Logging setup, SSH connection management, retry logic, validators
- Location: `migrator/utils/logging.py`, `migrator/utils/ssh.py`, `migrator/utils/retry.py`, `migrator/utils/validators.py`
- Depends on: Python standard library and utility packages
- Used by: All layers

## Data Flow

**CLI Command Execution:**

1. User runs: `python -m migrator --config config.yaml`
2. Entry point `migrator/__main__.py` invokes CLI
3. CLI parser in `migrator/cli.py` parses arguments
4. Logging configured via `migrator/utils/logging.py`
5. Configuration loaded via `migrator/config/loader.py`
6. State manager initialized with SQLite database (`migrator/db/state_manager.py`)
7. Source adapter (ZimbraSource) and destination adapter (MailcowDestination) created
8. MigrationOrchestrator instantiated with all components
9. Orchestrator executes migration phases:
   - Discovery: Query Zimbra for domains/accounts
   - Domain sync: Create domains in Mailcow
   - Account sync: Create accounts with password hashes
   - Distribution list sync: Create aliases/forwarding
   - Mail sync: Execute imapsync for each mailbox
10. State manager tracks progress after each operation
11. Report generated and displayed to user
12. Process exits with status code

**State Management:**
- SQLite database tracks: domains, accounts, aliases, mail sync status
- Each operation updates state atomically
- Resume: Orchestrator queries state to skip completed work
- Retry logic: Failed items tracked with attempt count

## Key Abstractions

**Adapter:**
- Purpose: Abstract source/destination systems behind common interface
- Examples: `migrator/sources/base.py` (SourceAdapter), `migrator/destinations/base.py` (DestinationAdapter)
- Pattern: Adapter pattern (interface for Zimbra and Mailcow operations)
- Concrete implementations: `migrator/sources/zimbra.py` (ZimbraSource), `migrator/destinations/mailcow.py` (MailcowDestination)

**Sync Module:**
- Purpose: Execute specific migration phase
- Examples: `migrator/sync/domain_sync.py` (DomainSync), `migrator/sync/account_sync.py` (AccountSync)
- Pattern: Strategy pattern (different sync strategies for different entities)
- Common interface: All sync modules use source/destination adapters and state manager

**State Manager:**
- Purpose: Persistent state tracking for resumable migrations
- Examples: `migrator/db/state_manager.py` (StateManager class)
- Pattern: Repository pattern (abstracts database operations)

**Orchestrator:**
- Purpose: Coordinate multi-phase workflow
- Examples: `migrator/sync/orchestrator.py` (MigrationOrchestrator)
- Pattern: Facade pattern (simplifies complex subsystem interactions)

## Entry Points

**CLI Entry:**
- Location: `migrator/__main__.py`
- Triggers: User runs `python -m migrator <args>`
- Responsibilities: Import and invoke CLI main function

**CLI Main:**
- Location: `migrator/cli.py` (main function)
- Triggers: Called by `__main__.py`
- Responsibilities: Argument parsing, configuration loading, orchestrator initialization

## Error Handling

**Strategy:** Exception-based with retry logic

**Patterns:**
- Custom exception hierarchy in `migrator/exceptions.py` (ConfigurationError, MigrationException)
- Try/catch at CLI level logs errors and exits with non-zero status
- Sync modules throw exceptions on failure
- Retry decorator via tenacity library (`migrator/utils/retry.py`)
- State manager tracks failed operations for retry

## Cross-Cutting Concerns

**Logging:**
- Configured in `migrator/utils/logging.py`
- Python logging module with file and console handlers
- Colored output via colorama in CLI (`migrator/cli.py`)
- Optional JSON structured logging via python-json-logger
- Log rotation configured (10MB max, 5 backups)

**Validation:**
- Configuration validation in `migrator/config/validator.py`
- Email validation via email-validator library
- SSH connection validation before migration starts

**State Persistence:**
- SQLite database for all state (`migrator/db/state_manager.py`)
- Atomic updates after each operation
- Backup before migration run

**Retry Logic:**
- Configurable retry with exponential backoff
- Tenacity library for retry decorators (`migrator/utils/retry.py`)
- Max attempts and backoff factor from config

**Progress Tracking:**
- tqdm progress bars for long-running operations
- Console output with colorama for status updates
- State manager provides counts and statistics

---

*Architecture analysis: 2026-01-13*
*Update when major patterns change*
