"""
Database schema definitions for migration state tracking.

This module contains all SQL DDL statements for creating the database schema.
"""

# Migration runs tracking
CREATE_MIGRATION_RUNS_TABLE = """
CREATE TABLE IF NOT EXISTS migration_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'running',
    dry_run BOOLEAN NOT NULL DEFAULT 0,
    total_domains INTEGER DEFAULT 0,
    total_accounts INTEGER DEFAULT 0,
    total_aliases INTEGER DEFAULT 0,
    total_distribution_lists INTEGER DEFAULT 0,
    errors_count INTEGER DEFAULT 0,
    config_snapshot TEXT,
    CONSTRAINT status_check CHECK(status IN ('running', 'completed', 'failed'))
);
"""

CREATE_MIGRATION_RUNS_INDEX = """
CREATE INDEX IF NOT EXISTS idx_migration_runs_started
ON migration_runs(started_at DESC);
"""

# Domains tracking
CREATE_DOMAINS_TABLE = """
CREATE TABLE IF NOT EXISTS domains (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_name TEXT NOT NULL UNIQUE,
    zimbra_id TEXT,
    mailcow_id TEXT,

    discovered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP,
    last_synced_at TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending',

    zimbra_data TEXT,
    mailcow_data TEXT,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    CONSTRAINT domain_status_check CHECK(status IN ('pending', 'created', 'failed', 'skipped'))
);
"""

CREATE_DOMAINS_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_domains_status ON domains(status);
CREATE INDEX IF NOT EXISTS idx_domains_domain_name ON domains(domain_name);
"""

# Accounts tracking
CREATE_ACCOUNTS_TABLE = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    domain_name TEXT NOT NULL,
    zimbra_id TEXT,
    mailcow_id TEXT,

    password_hash TEXT,
    password_scheme TEXT,

    discovered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP,
    last_mail_sync_at TIMESTAMP,
    last_mail_sync_status TEXT,
    status TEXT NOT NULL DEFAULT 'pending',

    zimbra_data TEXT,
    mailcow_data TEXT,
    mail_sync_stats TEXT,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    FOREIGN KEY (domain_name) REFERENCES domains(domain_name) ON DELETE CASCADE,
    CONSTRAINT account_status_check CHECK(status IN ('pending', 'created', 'syncing', 'synced', 'failed', 'skipped'))
);
"""

CREATE_ACCOUNTS_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_accounts_status ON accounts(status);
CREATE INDEX IF NOT EXISTS idx_accounts_email ON accounts(email);
CREATE INDEX IF NOT EXISTS idx_accounts_domain ON accounts(domain_name);
CREATE INDEX IF NOT EXISTS idx_accounts_last_sync ON accounts(last_mail_sync_at);
"""

# Aliases tracking
CREATE_ALIASES_TABLE = """
CREATE TABLE IF NOT EXISTS aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alias_email TEXT NOT NULL UNIQUE,
    target_email TEXT NOT NULL,
    domain_name TEXT NOT NULL,
    mailcow_id TEXT,

    discovered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending',

    zimbra_data TEXT,
    mailcow_data TEXT,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    FOREIGN KEY (target_email) REFERENCES accounts(email) ON DELETE CASCADE,
    FOREIGN KEY (domain_name) REFERENCES domains(domain_name) ON DELETE CASCADE,
    CONSTRAINT alias_status_check CHECK(status IN ('pending', 'created', 'failed', 'skipped'))
);
"""

CREATE_ALIASES_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_aliases_status ON aliases(status);
CREATE INDEX IF NOT EXISTS idx_aliases_alias_email ON aliases(alias_email);
CREATE INDEX IF NOT EXISTS idx_aliases_target_email ON aliases(target_email);
CREATE INDEX IF NOT EXISTS idx_aliases_domain ON aliases(domain_name);
"""

# Distribution lists tracking
CREATE_DISTRIBUTION_LISTS_TABLE = """
CREATE TABLE IF NOT EXISTS distribution_lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dl_email TEXT NOT NULL UNIQUE,
    domain_name TEXT NOT NULL,
    is_dynamic BOOLEAN DEFAULT 0,

    discovered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending',

    members TEXT,
    member_count INTEGER DEFAULT 0,
    zimbra_data TEXT,
    mailcow_data TEXT,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    FOREIGN KEY (domain_name) REFERENCES domains(domain_name) ON DELETE CASCADE,
    CONSTRAINT dl_status_check CHECK(status IN ('pending', 'created', 'failed', 'skipped'))
);
"""

CREATE_DISTRIBUTION_LISTS_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_distribution_lists_status ON distribution_lists(status);
CREATE INDEX IF NOT EXISTS idx_distribution_lists_email ON distribution_lists(dl_email);
CREATE INDEX IF NOT EXISTS idx_distribution_lists_domain ON distribution_lists(domain_name);
CREATE INDEX IF NOT EXISTS idx_distribution_lists_is_dynamic ON distribution_lists(is_dynamic);
"""

# Sync jobs tracking
CREATE_SYNC_JOBS_TABLE = """
CREATE TABLE IF NOT EXISTS sync_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL,
    email TEXT NOT NULL,

    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'queued',

    imapsync_command TEXT,
    imapsync_exit_code INTEGER,
    imapsync_output TEXT,

    messages_transferred INTEGER DEFAULT 0,
    messages_skipped INTEGER DEFAULT 0,
    bytes_transferred INTEGER DEFAULT 0,
    duration_seconds REAL,

    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
    CONSTRAINT sync_status_check CHECK(status IN ('queued', 'running', 'completed', 'failed', 'cancelled'))
);
"""

CREATE_SYNC_JOBS_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_sync_jobs_status ON sync_jobs(status);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_account ON sync_jobs(account_id);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_started ON sync_jobs(started_at DESC);
"""

# Error log tracking
CREATE_ERROR_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS error_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    migration_run_id INTEGER,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    entity_name TEXT,
    error_type TEXT,
    error_message TEXT NOT NULL,
    traceback TEXT,
    retry_count INTEGER DEFAULT 0,
    resolved BOOLEAN DEFAULT 0,

    FOREIGN KEY (migration_run_id) REFERENCES migration_runs(id) ON DELETE SET NULL
);
"""

CREATE_ERROR_LOG_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_error_log_entity ON error_log(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_error_log_timestamp ON error_log(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_error_log_resolved ON error_log(resolved);
"""

# All schema statements in order
ALL_SCHEMA_STATEMENTS = [
    CREATE_MIGRATION_RUNS_TABLE,
    CREATE_MIGRATION_RUNS_INDEX,
    CREATE_DOMAINS_TABLE,
    CREATE_DOMAINS_INDEXES,
    CREATE_ACCOUNTS_TABLE,
    CREATE_ACCOUNTS_INDEXES,
    CREATE_ALIASES_TABLE,
    CREATE_ALIASES_INDEXES,
    CREATE_DISTRIBUTION_LISTS_TABLE,
    CREATE_DISTRIBUTION_LISTS_INDEXES,
    CREATE_SYNC_JOBS_TABLE,
    CREATE_SYNC_JOBS_INDEXES,
    CREATE_ERROR_LOG_TABLE,
    CREATE_ERROR_LOG_INDEXES,
]


def init_database(connection):
    """
    Initialize the database schema.

    Args:
        connection: sqlite3.Connection object
    """
    cursor = connection.cursor()

    for statement in ALL_SCHEMA_STATEMENTS:
        # Split on semicolons for multi-statement strings
        for sql in statement.split(';'):
            sql = sql.strip()
            if sql:
                cursor.execute(sql)

    connection.commit()
