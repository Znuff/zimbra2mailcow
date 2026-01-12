# Technology Stack

**Analysis Date:** 2026-01-13

## Languages

**Primary:**
- Python 3.8+ - All application code

**Secondary:**
- YAML - Configuration files (`config.yaml.example`)
- Markdown - Documentation (`README.md`, `TESTING_GUIDE.md`, `IMPLEMENTATION_SUMMARY.md`)

## Runtime

**Environment:**
- Python 3.8+ (minimum version specified in `README.md`)
- No specific version constraints in requirements

**Package Manager:**
- pip - Python package installer
- Lockfile: None detected (using `requirements.txt` only)

## Frameworks

**Core:**
- None (vanilla Python CLI application)

**Testing:**
- Not currently implemented (empty `tests/` directory)

**Build/Dev:**
- No build step required
- Direct Python execution via `python -m migrator`

## Key Dependencies

**Critical:**
- paramiko 3.4.0 - SSH connection to Zimbra server for command execution (`requirements.txt`)
- requests 2.31.0 - HTTP client for Mailcow API calls (`requirements.txt`)
- pyyaml 6.0.1 - Configuration file parsing (`requirements.txt`)
- python-dotenv 1.0.0 - Environment variable management (`requirements.txt`)

**Infrastructure:**
- urllib3 2.1.0 - HTTP library (dependency of requests) (`requirements.txt`)
- paramiko for SSH/SFTP operations with Zimbra

**Utilities:**
- tenacity 8.2.3 - Retry logic and backoff (`requirements.txt`)
- tqdm 4.66.1 - Progress bars for migration operations (`requirements.txt`)
- tabulate 0.9.0 - Table formatting for reports (`requirements.txt`)
- colorama 0.4.6 - Colored terminal output (`requirements.txt`)
- email-validator 2.1.0 - Email address validation (`requirements.txt`)

**Logging:**
- python-json-logger 2.0.7 - Structured JSON logging (`requirements.txt`)

## Configuration

**Environment:**
- .env files for sensitive credentials (`.env.example` provided)
- Key variables: ZIMBRA_SSH_PASSWORD, MAILCOW_API_KEY, MIGRATION_FALLBACK_PASSWORD

**Build:**
- No build configuration (interpreted Python)
- Configuration via `config.yaml` (see `config.yaml.example`)

## Platform Requirements

**Development:**
- Any platform with Python 3.8+ (Windows/Linux/macOS)
- imapsync must be installed on system (external tool for mail sync)
- SSH access to Zimbra server required
- Mailcow API access required

**Production:**
- Same as development
- Typically run on server with network access to both Zimbra and Mailcow
- SQLite database stored locally (see `data/migration.db` in `config.yaml.example`)

## External Tools

**Required:**
- imapsync - Mail content synchronization tool (must be installed separately, not in `requirements.txt`)
  - Called via subprocess from `migrator/sync/mail_sync.py`
  - Used for actual IMAP-to-IMAP mail transfer

---

*Stack analysis: 2026-01-13*
*Update after major dependency changes*
