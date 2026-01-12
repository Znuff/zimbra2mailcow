"""
State Manager for tracking migration progress and state.

This module provides the StateManager class which handles all database
operations for tracking domains, accounts, aliases, sync jobs, and errors.
"""

import sqlite3
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

from .schema import init_database
from ..exceptions import DatabaseError


class StateManager:
    """Manages migration state in SQLite database."""

    def __init__(self, db_path: str):
        """
        Initialize StateManager.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self.connection = None

    def connect(self) -> None:
        """Establish database connection."""
        try:
            # Create directory if it doesn't exist
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

            self.connection = sqlite3.connect(self.db_path)
            self.connection.row_factory = sqlite3.Row  # Enable column access by name
        except sqlite3.Error as e:
            raise DatabaseError(f"Failed to connect to database: {e}")

    def disconnect(self) -> None:
        """Close database connection."""
        if self.connection:
            self.connection.close()
            self.connection = None

    def init_database(self) -> None:
        """Initialize database schema."""
        if not self.connection:
            raise DatabaseError("Not connected to database")

        try:
            init_database(self.connection)
        except sqlite3.Error as e:
            raise DatabaseError(f"Failed to initialize database: {e}")

    # Migration Run Operations

    def start_migration_run(self, dry_run: bool = False, config_snapshot: Dict = None) -> int:
        """
        Create a new migration run record.

        Args:
            dry_run: Whether this is a dry run
            config_snapshot: Configuration snapshot (will be JSON-encoded)

        Returns:
            Migration run ID
        """
        cursor = self.connection.cursor()
        config_json = json.dumps(config_snapshot) if config_snapshot else None

        cursor.execute("""
            INSERT INTO migration_runs (dry_run, config_snapshot)
            VALUES (?, ?)
        """, (1 if dry_run else 0, config_json))

        self.connection.commit()
        return cursor.lastrowid

    def complete_migration_run(self, run_id: int, status: str = 'completed') -> None:
        """
        Mark a migration run as completed.

        Args:
            run_id: Migration run ID
            status: Final status ('completed' or 'failed')
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE migration_runs
            SET completed_at = CURRENT_TIMESTAMP,
                status = ?
            WHERE id = ?
        """, (status, run_id))
        self.connection.commit()

    def update_migration_run_stats(self, run_id: int, stats: Dict[str, int]) -> None:
        """
        Update migration run statistics.

        Args:
            run_id: Migration run ID
            stats: Dictionary with counts (total_domains, total_accounts, etc.)
        """
        cursor = self.connection.cursor()

        set_clauses = []
        values = []

        for key, value in stats.items():
            if key in ['total_domains', 'total_accounts', 'total_aliases', 'errors_count']:
                set_clauses.append(f"{key} = ?")
                values.append(value)

        if set_clauses:
            values.append(run_id)
            sql = f"UPDATE migration_runs SET {', '.join(set_clauses)} WHERE id = ?"
            cursor.execute(sql, values)
            self.connection.commit()

    # Domain Operations

    def upsert_domain(self, domain_data: Dict[str, Any]) -> None:
        """
        Insert or update a domain record.

        Args:
            domain_data: Domain data dictionary
        """
        cursor = self.connection.cursor()

        cursor.execute("""
            INSERT INTO domains (domain_name, zimbra_id, zimbra_data, status)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(domain_name) DO UPDATE SET
                zimbra_id = excluded.zimbra_id,
                zimbra_data = excluded.zimbra_data,
                last_synced_at = CURRENT_TIMESTAMP
        """, (
            domain_data['domain_name'],
            domain_data.get('zimbra_id'),
            json.dumps(domain_data.get('zimbra_data', {})),
            domain_data.get('status', 'pending')
        ))

        self.connection.commit()

    def get_domain(self, domain_name: str) -> Optional[Dict[str, Any]]:
        """
        Get a domain record.

        Args:
            domain_name: Domain name

        Returns:
            Domain record as dictionary or None
        """
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM domains WHERE domain_name = ?", (domain_name,))
        row = cursor.fetchone()

        if row:
            return self._row_to_dict(row)
        return None

    def get_pending_domains(self) -> List[Dict[str, Any]]:
        """
        Get all domains that need processing.

        Returns:
            List of domain records
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT * FROM domains
            WHERE status = 'pending'
               OR (status = 'failed' AND retry_count < 3)
            ORDER BY discovered_at
        """)

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def mark_domain_created(self, domain_name: str, mailcow_data: Dict = None) -> None:
        """
        Mark a domain as successfully created.

        Args:
            domain_name: Domain name
            mailcow_data: Mailcow response data
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE domains
            SET status = 'created',
                created_at = CURRENT_TIMESTAMP,
                mailcow_data = ?,
                error_message = NULL
            WHERE domain_name = ?
        """, (json.dumps(mailcow_data) if mailcow_data else None, domain_name))

        self.connection.commit()

    def mark_domain_failed(self, domain_name: str, error: str) -> None:
        """
        Mark a domain as failed.

        Args:
            domain_name: Domain name
            error: Error message
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE domains
            SET status = 'failed',
                error_message = ?,
                retry_count = retry_count + 1
            WHERE domain_name = ?
        """, (error, domain_name))

        self.connection.commit()

    # Account Operations

    def upsert_account(self, account_data: Dict[str, Any]) -> None:
        """
        Insert or update an account record.

        Args:
            account_data: Account data dictionary
        """
        cursor = self.connection.cursor()

        cursor.execute("""
            INSERT INTO accounts (
                email, domain_name, zimbra_id, password_hash, password_scheme,
                zimbra_data, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                zimbra_id = excluded.zimbra_id,
                password_hash = excluded.password_hash,
                password_scheme = excluded.password_scheme,
                zimbra_data = excluded.zimbra_data,
                last_synced_at = CURRENT_TIMESTAMP
        """, (
            account_data['email'],
            account_data['domain_name'],
            account_data.get('zimbra_id'),
            account_data.get('password_hash'),
            account_data.get('password_scheme'),
            json.dumps(account_data.get('zimbra_data', {})),
            account_data.get('status', 'pending')
        ))

        self.connection.commit()

    def get_account(self, email: str) -> Optional[Dict[str, Any]]:
        """
        Get an account record.

        Args:
            email: Email address

        Returns:
            Account record as dictionary or None
        """
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM accounts WHERE email = ?", (email,))
        row = cursor.fetchone()

        if row:
            return self._row_to_dict(row)
        return None

    def get_pending_accounts(self) -> List[Dict[str, Any]]:
        """
        Get all accounts that need processing.

        Returns:
            List of account records
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT * FROM accounts
            WHERE status = 'pending'
               OR (status = 'failed' AND retry_count < 3)
            ORDER BY discovered_at
        """)

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def mark_account_created(self, email: str, mailcow_data: Dict = None) -> None:
        """
        Mark an account as successfully created.

        Args:
            email: Email address
            mailcow_data: Mailcow response data
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE accounts
            SET status = 'created',
                created_at = CURRENT_TIMESTAMP,
                mailcow_data = ?,
                error_message = NULL
            WHERE email = ?
        """, (json.dumps(mailcow_data) if mailcow_data else None, email))

        self.connection.commit()

    def mark_account_failed(self, email: str, error: str) -> None:
        """
        Mark an account as failed.

        Args:
            email: Email address
            error: Error message
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE accounts
            SET status = 'failed',
                error_message = ?,
                retry_count = retry_count + 1
            WHERE email = ?
        """, (error, email))

        self.connection.commit()

    def mark_account_synced(self, email: str) -> None:
        """
        Mark an account's mail as successfully synced.

        Args:
            email: Email address
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE accounts
            SET status = 'synced',
                last_mail_sync_at = CURRENT_TIMESTAMP,
                last_mail_sync_status = 'success'
            WHERE email = ?
        """, (email,))

        self.connection.commit()

    def get_accounts_needing_mail_sync(self, resync_hours: int = 24) -> List[Dict[str, Any]]:
        """
        Get accounts that need mail synchronization.

        Args:
            resync_hours: Hours since last sync to trigger resync

        Returns:
            List of account records
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT * FROM accounts
            WHERE status = 'created'
               AND (
                   last_mail_sync_at IS NULL
                   OR datetime(last_mail_sync_at, '+' || ? || ' hours') < datetime('now')
               )
            ORDER BY last_mail_sync_at NULLS FIRST
        """, (resync_hours,))

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    # Alias Operations

    def upsert_alias(self, alias_data: Dict[str, Any]) -> None:
        """
        Insert or update an alias record.

        Args:
            alias_data: Alias data dictionary
        """
        cursor = self.connection.cursor()

        cursor.execute("""
            INSERT INTO aliases (
                alias_email, target_email, domain_name, zimbra_data, status
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(alias_email) DO UPDATE SET
                target_email = excluded.target_email,
                domain_name = excluded.domain_name,
                zimbra_data = excluded.zimbra_data
        """, (
            alias_data['alias_email'],
            alias_data['target_email'],
            alias_data['domain_name'],
            json.dumps(alias_data.get('zimbra_data', {})),
            alias_data.get('status', 'pending')
        ))

        self.connection.commit()

    def get_pending_aliases(self, account_email: str = None) -> List[Dict[str, Any]]:
        """
        Get pending aliases, optionally filtered by account.

        Args:
            account_email: Filter by target email (optional)

        Returns:
            List of alias records
        """
        cursor = self.connection.cursor()

        if account_email:
            cursor.execute("""
                SELECT * FROM aliases
                WHERE target_email = ?
                  AND (status = 'pending' OR (status = 'failed' AND retry_count < 3))
                ORDER BY discovered_at
            """, (account_email,))
        else:
            cursor.execute("""
                SELECT * FROM aliases
                WHERE status = 'pending'
                   OR (status = 'failed' AND retry_count < 3)
                ORDER BY discovered_at
            """)

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def mark_alias_created(self, alias_email: str, mailcow_data: Dict = None) -> None:
        """
        Mark an alias as successfully created.

        Args:
            alias_email: Alias email address
            mailcow_data: Mailcow response data
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE aliases
            SET status = 'created',
                created_at = CURRENT_TIMESTAMP,
                mailcow_data = ?,
                error_message = NULL
            WHERE alias_email = ?
        """, (json.dumps(mailcow_data) if mailcow_data else None, alias_email))

        self.connection.commit()

    def mark_alias_failed(self, alias_email: str, error: str) -> None:
        """
        Mark an alias as failed.

        Args:
            alias_email: Alias email address
            error: Error message
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE aliases
            SET status = 'failed',
                error_message = ?,
                retry_count = retry_count + 1
            WHERE alias_email = ?
        """, (error, alias_email))

        self.connection.commit()

    # Distribution List Operations

    def upsert_distribution_list(self, dl_data: Dict[str, Any]) -> None:
        """
        Insert or update a distribution list record.

        Args:
            dl_data: Distribution list data dictionary
        """
        cursor = self.connection.cursor()

        members_json = json.dumps(dl_data.get('members', []))

        cursor.execute("""
            INSERT INTO distribution_lists (
                dl_email, domain_name, is_dynamic, members, member_count,
                zimbra_data, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(dl_email) DO UPDATE SET
                members = excluded.members,
                member_count = excluded.member_count,
                zimbra_data = excluded.zimbra_data,
                is_dynamic = excluded.is_dynamic
        """, (
            dl_data['dl_email'],
            dl_data['domain_name'],
            1 if dl_data.get('is_dynamic') else 0,
            members_json,
            len(dl_data.get('members', [])),
            json.dumps(dl_data.get('zimbra_data', {})),
            dl_data.get('status', 'pending')
        ))

        self.connection.commit()

    def get_distribution_list(self, dl_email: str) -> Optional[Dict[str, Any]]:
        """
        Get a distribution list record.

        Args:
            dl_email: Distribution list email address

        Returns:
            Distribution list record as dictionary or None
        """
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM distribution_lists WHERE dl_email = ?", (dl_email,))
        row = cursor.fetchone()

        if row:
            return self._row_to_dict(row)
        return None

    def get_pending_distribution_lists(self) -> List[Dict[str, Any]]:
        """
        Get all distribution lists that need processing.

        Excludes dynamic DLs and respects retry limits.

        Returns:
            List of distribution list records
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT * FROM distribution_lists
            WHERE (status = 'pending' OR (status = 'failed' AND retry_count < 3))
              AND is_dynamic = 0
            ORDER BY discovered_at
        """)

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def mark_distribution_list_created(self, dl_email: str, mailcow_data: Dict = None) -> None:
        """
        Mark a distribution list as successfully created.

        Args:
            dl_email: Distribution list email address
            mailcow_data: Mailcow response data
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE distribution_lists
            SET status = 'created',
                created_at = CURRENT_TIMESTAMP,
                mailcow_data = ?,
                error_message = NULL
            WHERE dl_email = ?
        """, (json.dumps(mailcow_data) if mailcow_data else None, dl_email))

        self.connection.commit()

    def mark_distribution_list_failed(self, dl_email: str, error: str) -> None:
        """
        Mark a distribution list as failed.

        Args:
            dl_email: Distribution list email address
            error: Error message
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE distribution_lists
            SET status = 'failed',
                error_message = ?,
                retry_count = retry_count + 1
            WHERE dl_email = ?
        """, (error, dl_email))

        self.connection.commit()

    def mark_distribution_list_skipped(self, dl_email: str, reason: str) -> None:
        """
        Mark a distribution list as skipped (e.g., dynamic DL).

        Args:
            dl_email: Distribution list email address
            reason: Reason for skipping
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE distribution_lists
            SET status = 'skipped',
                error_message = ?
            WHERE dl_email = ?
        """, (reason, dl_email))

        self.connection.commit()

    def get_dynamic_distribution_lists(self) -> List[Dict[str, Any]]:
        """
        Get all dynamic distribution lists (for reporting).

        Dynamic DLs cannot be migrated and are skipped.

        Returns:
            List of dynamic distribution list records
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT * FROM distribution_lists
            WHERE is_dynamic = 1
            ORDER BY dl_email
        """)

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    # Sync Job Operations

    def create_sync_job(self, email: str, account_id: int) -> int:
        """
        Create a new sync job record.

        Args:
            email: Email address
            account_id: Account ID

        Returns:
            Sync job ID
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            INSERT INTO sync_jobs (account_id, email, status)
            VALUES (?, ?, 'queued')
        """, (account_id, email))

        self.connection.commit()
        return cursor.lastrowid

    def update_sync_job(self, job_id: int, status: str, stats: Dict = None,
                        command: str = None, exit_code: int = None, output: str = None) -> None:
        """
        Update sync job status and statistics.

        Args:
            job_id: Sync job ID
            status: Job status
            stats: Statistics dictionary
            command: Command executed
            exit_code: Exit code
            output: Command output
        """
        cursor = self.connection.cursor()

        updates = ["status = ?"]
        values = [status]

        if status in ['completed', 'failed', 'cancelled']:
            updates.append("completed_at = CURRENT_TIMESTAMP")

        if command:
            updates.append("imapsync_command = ?")
            values.append(command)

        if exit_code is not None:
            updates.append("imapsync_exit_code = ?")
            values.append(exit_code)

        if output:
            updates.append("imapsync_output = ?")
            values.append(output)

        if stats:
            if 'messages_transferred' in stats:
                updates.append("messages_transferred = ?")
                values.append(stats['messages_transferred'])
            if 'messages_skipped' in stats:
                updates.append("messages_skipped = ?")
                values.append(stats['messages_skipped'])
            if 'bytes_transferred' in stats:
                updates.append("bytes_transferred = ?")
                values.append(stats['bytes_transferred'])
            if 'duration_seconds' in stats:
                updates.append("duration_seconds = ?")
                values.append(stats['duration_seconds'])
            if 'error' in stats:
                updates.append("error_message = ?")
                values.append(stats['error'])

        values.append(job_id)

        sql = f"UPDATE sync_jobs SET {', '.join(updates)} WHERE id = ?"
        cursor.execute(sql, values)
        self.connection.commit()

    # Error Log Operations

    def log_error(self, entity_type: str, entity_name: str, error_message: str,
                   traceback_str: str = None, migration_run_id: int = None,
                   entity_id: int = None, error_type: str = None) -> None:
        """
        Log an error to the error_log table.

        Args:
            entity_type: Type of entity (domain, account, alias, sync_job)
            entity_name: Name/identifier of the entity
            error_message: Error message
            traceback_str: Full traceback (optional)
            migration_run_id: Migration run ID (optional)
            entity_id: Entity ID (optional)
            error_type: Error type category (optional)
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            INSERT INTO error_log (
                migration_run_id, entity_type, entity_id, entity_name,
                error_type, error_message, traceback
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            migration_run_id, entity_type, entity_id, entity_name,
            error_type, error_message, traceback_str
        ))

        self.connection.commit()

    # Reporting Operations

    def get_migration_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive migration statistics.

        Returns:
            Dictionary with migration statistics
        """
        cursor = self.connection.cursor()

        summary = {}

        # Domain stats
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'created' THEN 1 ELSE 0 END) as created,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) as skipped
            FROM domains
        """)
        summary['domains'] = dict(cursor.fetchone())

        # Account stats
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'created' THEN 1 ELSE 0 END) as created,
                SUM(CASE WHEN status = 'synced' THEN 1 ELSE 0 END) as synced,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) as skipped
            FROM accounts
        """)
        summary['accounts'] = dict(cursor.fetchone())

        # Alias stats
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'created' THEN 1 ELSE 0 END) as created,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) as skipped
            FROM aliases
        """)
        summary['aliases'] = dict(cursor.fetchone())

        # Sync job stats
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as completed,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'running' THEN 1 ELSE 0 END) as running,
                SUM(CASE WHEN status = 'queued' THEN 1 ELSE 0 END) as queued,
                SUM(messages_transferred) as total_messages,
                SUM(bytes_transferred) as total_bytes
            FROM sync_jobs
        """)
        summary['sync_jobs'] = dict(cursor.fetchone())

        # Error stats
        cursor.execute("""
            SELECT COUNT(*) as total_errors,
                   SUM(CASE WHEN resolved = 0 THEN 1 ELSE 0 END) as unresolved
            FROM error_log
        """)
        summary['errors'] = dict(cursor.fetchone())

        return summary

    # Helper Methods

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """
        Convert sqlite3.Row to dictionary.

        Args:
            row: sqlite3.Row object

        Returns:
            Dictionary representation
        """
        return {key: row[key] for key in row.keys()}

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
