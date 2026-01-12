# Codebase Structure

**Analysis Date:** 2026-01-13

## Directory Layout

```
zimbra-migrator/
├── migrator/              # Main application package
│   ├── config/           # Configuration loading and validation
│   ├── db/               # Database schema and state management
│   ├── sources/          # Source adapters (Zimbra)
│   ├── destinations/     # Destination adapters (Mailcow)
│   ├── sync/             # Migration sync modules
│   ├── utils/            # Shared utilities
│   ├── __init__.py       # Package metadata
│   ├── __main__.py       # CLI entry point
│   ├── cli.py            # Command-line interface
│   └── exceptions.py     # Custom exception classes
├── data/                 # Runtime data (SQLite database)
├── logs/                 # Application logs
├── tests/                # Test files (currently empty)
├── .claude/              # Claude Code configuration
├── .planning/            # Project planning documents
├── requirements.txt      # Python dependencies
├── config.yaml.example   # Configuration template
├── .env.example          # Environment variables template
├── .gitignore            # Git ignore rules
└── README.md             # User documentation
```

## Directory Purposes

**migrator/**
- Purpose: Main application package containing all source code
- Contains: Python modules organized by functional area
- Key files: `cli.py` (main CLI), `__main__.py` (entry point), `exceptions.py` (error types)
- Subdirectories: config, db, sources, destinations, sync, utils

**migrator/config/**
- Purpose: Configuration management
- Contains: Configuration loading from YAML and env vars, validation logic
- Key files: `loader.py` (ConfigLoader class), `validator.py` (validation functions)
- Subdirectories: None

**migrator/db/**
- Purpose: Database schema and state persistence
- Contains: SQLite schema definition, state manager for tracking progress
- Key files: `schema.py` (table definitions), `state_manager.py` (StateManager class)
- Subdirectories: None

**migrator/sources/**
- Purpose: Source system adapters (where data comes from)
- Contains: Base adapter interface and Zimbra implementation
- Key files: `base.py` (SourceAdapter abstract class), `zimbra.py` (ZimbraSource implementation)
- Subdirectories: None

**migrator/destinations/**
- Purpose: Destination system adapters (where data goes to)
- Contains: Base adapter interface and Mailcow implementation
- Key files: `base.py` (DestinationAdapter abstract class), `mailcow.py` (MailcowDestination implementation)
- Subdirectories: None

**migrator/sync/**
- Purpose: Migration phase implementations
- Contains: Sync modules for domains, accounts, distribution lists, and mail
- Key files:
  - `orchestrator.py` (MigrationOrchestrator - coordinates all phases)
  - `domain_sync.py` (DomainSync - domain migration)
  - `account_sync.py` (AccountSync - account migration)
  - `distribution_list_sync.py` (DistributionListSync - alias/list migration)
  - `mail_sync.py` (MailSync - mail content sync via imapsync)
- Subdirectories: None

**migrator/utils/**
- Purpose: Shared utility functions and helpers
- Contains: Logging, SSH management, retry logic, validators
- Key files:
  - `logging.py` (logging configuration)
  - `ssh.py` (SSH connection management)
  - `retry.py` (retry decorators)
  - `validators.py` (validation functions)
- Subdirectories: None

**data/**
- Purpose: Runtime data storage
- Contains: SQLite database file, backups
- Key files: `migration.db` (created at runtime)
- Subdirectories: `backups/` (automatic database backups)

**logs/**
- Purpose: Application log files
- Contains: Rotating log files
- Key files: `migration.log` (main log file)
- Subdirectories: None

**tests/**
- Purpose: Test files
- Contains: Currently empty (no tests implemented)
- Key files: `.gitkeep` (placeholder)
- Subdirectories: None

**.planning/**
- Purpose: GSD planning documents
- Contains: Codebase documentation
- Key files: Created by `/gsd:map-codebase`
- Subdirectories: `codebase/` (this documentation)

## Key File Locations

**Entry Points:**
- `migrator/__main__.py` - Package entry point (enables `python -m migrator`)
- `migrator/cli.py` - Main CLI implementation with argument parser

**Configuration:**
- `config.yaml.example` - Configuration file template
- `.env.example` - Environment variables template
- `migrator/config/loader.py` - Configuration loading logic
- `migrator/config/validator.py` - Configuration validation

**Core Logic:**
- `migrator/sync/orchestrator.py` - Main orchestration logic
- `migrator/sync/domain_sync.py` - Domain migration
- `migrator/sync/account_sync.py` - Account migration
- `migrator/sync/mail_sync.py` - Mail content synchronization
- `migrator/sources/zimbra.py` - Zimbra data extraction
- `migrator/destinations/mailcow.py` - Mailcow data creation

**Testing:**
- `tests/` - Empty test directory (no tests implemented)

**Documentation:**
- `README.md` - User-facing documentation
- `TESTING_GUIDE.md` - Testing procedures
- `IMPLEMENTATION_SUMMARY.md` - Implementation details
- `CODE_CHANGES.md` - Change log

## Naming Conventions

**Files:**
- snake_case.py - All Python source files
- lowercase.yaml - Configuration files
- UPPERCASE.md - Documentation files (README, TESTING_GUIDE, etc.)

**Directories:**
- snake_case - All directories
- Plural for collections: utils, sources, destinations, tests
- Singular for single-purpose: config, db, sync

**Special Patterns:**
- `__init__.py` - Package initialization files
- `__main__.py` - Package entry point
- `.example` suffix - Template files for user customization

## Where to Add New Code

**New Source System:**
- Primary code: `migrator/sources/{system_name}.py`
- Base class: Inherit from `migrator/sources/base.py` (SourceAdapter)
- Tests: `tests/sources/test_{system_name}.py` (when tests implemented)

**New Destination System:**
- Primary code: `migrator/destinations/{system_name}.py`
- Base class: Inherit from `migrator/destinations/base.py` (DestinationAdapter)
- Tests: `tests/destinations/test_{system_name}.py` (when tests implemented)

**New Sync Phase:**
- Primary code: `migrator/sync/{phase_name}_sync.py`
- Integration: Add to `migrator/sync/orchestrator.py`
- Tests: `tests/sync/test_{phase_name}_sync.py` (when tests implemented)

**New Utility Function:**
- Primary code: `migrator/utils/{category}.py`
- Tests: `tests/utils/test_{category}.py` (when tests implemented)

**New Configuration Option:**
- Schema: Update `config.yaml.example`
- Validation: Update `migrator/config/validator.py`
- Loading: May need updates to `migrator/config/loader.py`

## Special Directories

**data/**
- Purpose: Runtime data (SQLite database, backups)
- Source: Created by application at runtime
- Committed: No (in `.gitignore`)

**logs/**
- Purpose: Application log files
- Source: Created by logging subsystem at runtime
- Committed: No (in `.gitignore`)

**.planning/**
- Purpose: GSD project documentation
- Source: Created by GSD workflows
- Committed: Typically yes (for project continuity)

**__pycache__/**
- Purpose: Python bytecode cache
- Source: Auto-generated by Python interpreter
- Committed: No (in `.gitignore`)

---

*Structure analysis: 2026-01-13*
*Update when directory structure changes*
