# Zimbra to Mailcow Migration Tool

A comprehensive Python-based tool for migrating domains, accounts (with password hashes), aliases, and mail content from Zimbra 0.8.6 to Mailcow Dockerized.

## Features

- **Complete Migration**: Migrates domains, accounts, aliases, and mail content
- **Password Hash Migration**: Preserves existing password hashes where possible
- **Resumable**: Supports incremental and interrupted migrations
- **State Tracking**: SQLite database tracks migration progress
- **Mail Synchronization**: Uses imapsync for reliable mail content migration
- **Error Handling**: Comprehensive error tracking and retry logic
- **Dry-run Mode**: Test migrations without making changes

## Requirements

- Python 3.8+
- SSH access to Zimbra server
- Mailcow API access
- imapsync (must be installed on the system)

## Installation

1. Clone or download this project
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Copy configuration examples:
   ```bash
   cp config.yaml.example config.yaml
   cp .env.example .env
   ```

4. Edit `config.yaml` and `.env` with your settings

## Usage

### Initialize Database
```bash
python -m migrator --init-db
```

### Test Connections
```bash
python -m migrator --test-zimbra
python -m migrator --test-mailcow
```

### Dry Run
```bash
python -m migrator --config config.yaml --dry-run
```

### Full Migration
```bash
python -m migrator --config config.yaml
```

### Specific Phases
```bash
# Domains only
python -m migrator --domains-only

# Accounts only (includes aliases)
python -m migrator --accounts-only

# Mail content only
python -m migrator --mail-only
```

### Resume Migration
```bash
python -m migrator --resume
```

### Status and Reports
```bash
python -m migrator --status
python -m migrator --report
```

## Configuration

See `config.yaml.example` and `.env.example` for configuration options.

Key configuration areas:
- Zimbra SSH connection details
- Mailcow API credentials
- Migration settings (concurrency, retries, filters)
- Mail sync options (imapsync parameters)
- Logging configuration

## Migration Workflow

1. **Discovery**: Discovers all domains and accounts from Zimbra
2. **Domain Migration**: Creates domains in Mailcow
3. **Account Migration**: Creates accounts with password hashes and aliases
4. **Mail Sync**: Syncs mail content using imapsync
5. **Reporting**: Generates migration summary

## Resumability

The tool can be run multiple times:
- Skips already-completed work
- Retries failed items (up to max attempts)
- Performs incremental mail sync
- Discovers and migrates new accounts/aliases

## License

MIT

## Support

For issues and questions, please refer to the project documentation.
