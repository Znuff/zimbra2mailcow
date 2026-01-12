# External Integrations

**Analysis Date:** 2026-01-13

## APIs & External Services

**Zimbra Server:**
- Zimbra 0.8.6 - Source email server for migration
  - SDK/Client: Custom SSH client via paramiko (`migrator/sources/zimbra.py`)
  - Auth: SSH key or password (ZIMBRA_SSH_PASSWORD env var)
  - Commands used: `/opt/zimbra/bin/zmprov` for querying domains, accounts, aliases
  - IMAP access: Port 993 with SSL for mail content retrieval

**Mailcow API:**
- Mailcow Dockerized - Destination email server
  - SDK/Client: REST API via requests library (`migrator/destinations/mailcow.py`)
  - Auth: API key in MAILCOW_API_KEY env var
  - Endpoints used: Domain creation, account creation, alias management
  - IMAP access: Port 993 with SSL for mail content delivery

**External Tools:**
- imapsync - Mail synchronization utility
  - Integration method: Subprocess execution (`migrator/sync/mail_sync.py`)
  - Auth: Passes credentials via command-line arguments
  - Options: Configurable via `config.yaml` under `migration.mail_sync.imapsync_options`

## Data Storage

**Databases:**
- SQLite - Migration state tracking
  - Connection: Local file at `data/migration.db` (configurable in `config.yaml`)
  - Client: Python built-in sqlite3 module (`migrator/db/state_manager.py`, `migrator/db/schema.py`)
  - Migrations: Schema defined in `migrator/db/schema.py`
  - Backup: Automatic backup before each run (configurable)

**File Storage:**
- Local filesystem - Log files and database backups
  - Location: `logs/` for log files, `data/backups/` for database backups
  - No cloud storage integration

**Caching:**
- None (no Redis or memcache integration)

## Authentication & Identity

**Auth Provider:**
- None (direct credential management)
  - SSH: Username/password or SSH key for Zimbra access
  - API: API key for Mailcow access
  - Credentials stored: Environment variables via .env file

**Password Migration:**
- Zimbra password hashes - Extracted via SSH commands
  - Method: `zmprov` commands to retrieve password hashes
  - Migration: Direct hash migration when possible (`migrator/sync/account_sync.py`)
  - Fallback: Configurable fallback password (MIGRATION_FALLBACK_PASSWORD env var)

## Monitoring & Observability

**Error Tracking:**
- None (no Sentry or similar service integration)
  - Errors logged to file and console only

**Analytics:**
- None (no analytics service integration)

**Logs:**
- File-based logging - Local log files
  - Location: `logs/migration.log` (configurable in `config.yaml`)
  - Format: Configurable, default text format
  - Rotation: Max 10MB, 5 backup files (configurable)
  - Structured logging: Optional JSON format via python-json-logger

## CI/CD & Deployment

**Hosting:**
- Manual deployment - Typically run on server or administrator workstation
  - Deployment: Manual installation via pip
  - Environment vars: Set via .env file

**CI Pipeline:**
- None detected (no GitHub Actions, GitLab CI, or similar configuration files)

## Environment Configuration

**Development:**
- Required env vars: ZIMBRA_SSH_PASSWORD (optional if using key), MAILCOW_API_KEY, MIGRATION_FALLBACK_PASSWORD (optional)
- Secrets location: .env file (gitignored, see `.env.example`)
- Mock/stub services: Not implemented (requires actual Zimbra and Mailcow access)

**Staging:**
- No staging environment configuration detected
- Would use same pattern as production with different credentials

**Production:**
- Secrets management: .env file on migration server
- Configuration: `config.yaml` with production endpoints
- Failover/redundancy: Not applicable (one-time migration tool)

## Webhooks & Callbacks

**Incoming:**
- None

**Outgoing:**
- None

## SSH/Remote Access

**Zimbra SSH Access:**
- Protocol: SSH (port 22, configurable)
- Purpose: Execute `zmprov` commands to query and extract data
- Implementation: `migrator/utils/ssh.py` for connection management
- Authentication: Key-based (preferred) or password-based
- Connection pooling: Single connection maintained during migration

## IMAP Connections

**Source (Zimbra):**
- Endpoint: Configured in `config.yaml` under `zimbra.imap`
- Port: 993 (SSL/TLS)
- Purpose: Mail content retrieval via imapsync
- Implementation: Credentials passed to imapsync subprocess

**Destination (Mailcow):**
- Endpoint: Configured in `config.yaml` under `mailcow.imap`
- Port: 993 (SSL/TLS)
- Purpose: Mail content delivery via imapsync
- Implementation: Credentials passed to imapsync subprocess

---

*Integration audit: 2026-01-13*
*Update when adding/removing external services*
