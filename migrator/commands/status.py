"""
Status and reporting commands.

Handles --status and --report commands for displaying migration progress.
"""

import traceback
from pathlib import Path
from typing import Optional

from ..config.loader import ConfigLoader
from ..db.state_manager import StateManager
from .utils import (
    print_success,
    print_error,
    print_warning,
    print_info,
    format_bytes
)


class StatusCommand:
    """Handles status and reporting operations."""

    @staticmethod
    def show_status(config_path: Optional[str] = None) -> int:
        """
        Show migration status and statistics.

        Args:
            config_path: Path to configuration file (optional)

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        try:
            # Load config to get database path
            if config_path:
                loader = ConfigLoader(config_path)
                config = loader.load()
            else:
                loader = ConfigLoader()
                config = loader._get_default_config()

            db_path = config['database']['path']

            if not Path(db_path).exists():
                print_warning("Database not found. Run with --init-db first.")
                return 1

            # Get statistics
            with StateManager(db_path) as state:
                summary = state.get_migration_summary()

            # Print status
            StatusCommand._print_summary(summary)

            return 0

        except Exception as e:
            print_error(f"Failed to get status: {e}")
            traceback.print_exc()
            return 1

    @staticmethod
    def generate_report(config_path: Optional[str] = None) -> int:
        """
        Generate detailed migration report.

        Args:
            config_path: Path to configuration file (optional)

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        # For now, report is same as status with more detail
        # In the future, this could generate HTML/PDF reports
        print_info("Generating migration report...\n")
        return StatusCommand.show_status(config_path)

    @staticmethod
    def _print_summary(summary: dict) -> None:
        """
        Print formatted migration summary.

        Args:
            summary: Dictionary with migration statistics
        """
        print_info("\n" + "=" * 60)
        print_info("MIGRATION STATUS")
        print_info("=" * 60 + "\n")

        # Domains
        domains = summary['domains']
        print_info(f"DOMAINS: {domains['total']} total")
        print_success(f"  Created: {domains['created']}")
        print_warning(f"  Pending: {domains['pending']}")
        print_error(f"  Failed:  {domains['failed']}")
        if domains['skipped']:
            print_info(f"  Skipped: {domains['skipped']}")
        print()

        # Accounts
        accounts = summary['accounts']
        print_info(f"ACCOUNTS: {accounts['total']} total")
        print_success(f"  Created: {accounts['created']}")
        print_success(f"  Synced:  {accounts['synced']}")
        print_warning(f"  Pending: {accounts['pending']}")
        print_error(f"  Failed:  {accounts['failed']}")
        if accounts['skipped']:
            print_info(f"  Skipped: {accounts['skipped']}")
        print()

        # Aliases
        aliases = summary['aliases']
        print_info(f"ALIASES: {aliases['total']} total")
        print_success(f"  Created: {aliases['created']}")
        print_warning(f"  Pending: {aliases['pending']}")
        print_error(f"  Failed:  {aliases['failed']}")
        if aliases['skipped']:
            print_info(f"  Skipped: {aliases['skipped']}")
        print()

        # Distribution Lists
        dls = summary.get('distribution_lists', {})
        if dls and dls.get('total', 0) > 0:
            print_info(f"DISTRIBUTION LISTS: {dls['total']} total")
            print_success(f"  Created: {dls['created']}")
            print_warning(f"  Pending: {dls['pending']}")
            print_error(f"  Failed:  {dls['failed']}")
            if dls['skipped']:
                print_info(f"  Skipped: {dls['skipped']}")
            if dls.get('dynamic', 0) > 0:
                print_warning(f"  Dynamic: {dls['dynamic']} (require manual setup)")
            print()

        # Sync Jobs
        sync_jobs = summary['sync_jobs']
        if sync_jobs['total'] > 0:
            print_info(f"MAIL SYNC JOBS: {sync_jobs['total']} total")
            print_success(f"  Completed: {sync_jobs['completed']}")
            print_warning(f"  Running:   {sync_jobs['running']}")
            print_warning(f"  Queued:    {sync_jobs['queued']}")
            print_error(f"  Failed:    {sync_jobs['failed']}")

            if sync_jobs['total_messages']:
                messages = sync_jobs['total_messages'] or 0
                print_info(f"  Messages transferred: {messages:,}")

            if sync_jobs['total_bytes']:
                bytes_val = sync_jobs['total_bytes'] or 0
                print_info(f"  Data transferred: {format_bytes(bytes_val)}")

            print()

        # Errors
        errors = summary['errors']
        if errors['total_errors'] > 0:
            print_error(f"\nERRORS: {errors['total_errors']} total")
            print_error(f"  Unresolved: {errors['unresolved']}")

        print_info("\n" + "=" * 60 + "\n")
