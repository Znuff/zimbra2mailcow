"""
Command-line interface for Zimbra to Mailcow migration tool.

Provides the main entry point and argument parsing, delegating to command modules.
"""

import argparse
import sys
import logging

from colorama import init as colorama_init

from .commands import InitCommand, TestCommand, StatusCommand, MigrateCommand
from .commands.utils import print_error

# Initialize colorama
colorama_init(autoreset=True)


def create_parser() -> argparse.ArgumentParser:
    """
    Create and configure the argument parser.

    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        description='Zimbra to Mailcow Migration Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Initialize database
  python -m migrator --init-db

  # Test connections
  python -m migrator --test-zimbra
  python -m migrator --test-mailcow

  # Run full migration
  python -m migrator --config config.yaml

  # Dry run (no changes)
  python -m migrator --config config.yaml --dry-run

  # Migrate only domains
  python -m migrator --config config.yaml --domains-only

  # Migrate only accounts
  python -m migrator --config config.yaml --accounts-only

  # Migrate only distribution lists
  python -m migrator --config config.yaml --distribution-lists-only

  # Sync mail only (accounts must exist)
  python -m migrator --config config.yaml --mail-only

  # Migrate specific account
  python -m migrator --config config.yaml --account user@example.com

  # Migrate accounts from file
  python -m migrator --config config.yaml --accounts-from-file accounts.txt

  # Override mail sync threshold
  python -m migrator --config config.yaml --mail-sync-threshold 50000

  # Use pipeline mode (parallel account creation and mail sync)
  python -m migrator --config config.yaml --pipeline-mode

  # Check migration status
  python -m migrator --status

  # Generate detailed report
  python -m migrator --report

  # Resume migration
  python -m migrator --resume
        """
    )

    parser.add_argument(
        '--config',
        type=str,
        default=None,
        help='Path to YAML configuration file'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Run migration in dry-run mode (no actual changes)'
    )

    parser.add_argument(
        '--init-db',
        action='store_true',
        help='Initialize or reinitialize the migration database'
    )

    parser.add_argument(
        '--test-zimbra',
        action='store_true',
        help='Test connection to Zimbra server'
    )

    parser.add_argument(
        '--test-mailcow',
        action='store_true',
        help='Test connection to Mailcow API'
    )

    parser.add_argument(
        '--domains-only',
        action='store_true',
        help='Migrate only domains (skip accounts and mail)'
    )

    parser.add_argument(
        '--accounts-only',
        action='store_true',
        help='Migrate only accounts (requires domains to be migrated first)'
    )

    parser.add_argument(
        '--distribution-lists-only',
        action='store_true',
        help='Migrate only distribution lists (requires domains and accounts to be migrated first)'
    )

    parser.add_argument(
        '--mail-only',
        action='store_true',
        help='Sync mail only (requires accounts to be migrated first)'
    )

    parser.add_argument(
        '--status',
        action='store_true',
        help='Show migration status and statistics'
    )

    parser.add_argument(
        '--report',
        action='store_true',
        help='Generate detailed migration report'
    )

    parser.add_argument(
        '--resume',
        action='store_true',
        help='Resume previous migration from where it stopped'
    )

    parser.add_argument(
        '--domain',
        type=str,
        help='Migrate specific domain only'
    )

    parser.add_argument(
        '--account',
        type=str,
        help='Migrate specific account only (email address)'
    )

    parser.add_argument(
        '--accounts-from-file',
        type=str,
        help='Migrate accounts listed in file (one email per line)'
    )

    parser.add_argument(
        '--mail-sync-threshold',
        type=int,
        help='Override max message threshold for mail sync (default: from config)'
    )

    parser.add_argument(
        '--pipeline-mode',
        action='store_true',
        help='Start mail sync as accounts are created (parallel pipeline)'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose output (DEBUG level logging)'
    )

    return parser


def main() -> int:
    """
    Main entry point for the CLI.

    Returns:
        Exit code
    """
    parser = create_parser()
    args = parser.parse_args()

    # Override logging level if verbose
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)

    # Handle different modes
    if args.init_db:
        return InitCommand.execute(args.config)

    elif args.test_zimbra:
        if not args.config:
            print_error("--config is required for --test-zimbra")
            return 1
        return TestCommand.test_zimbra(args.config)

    elif args.test_mailcow:
        if not args.config:
            print_error("--config is required for --test-mailcow")
            return 1
        return TestCommand.test_mailcow(args.config)

    elif args.status:
        return StatusCommand.show_status(args.config)

    elif args.report:
        return StatusCommand.generate_report(args.config)

    elif args.config:
        # Run migration
        return MigrateCommand.execute(
            config_path=args.config,
            dry_run=args.dry_run,
            domains_only=args.domains_only,
            accounts_only=args.accounts_only,
            distribution_lists_only=args.distribution_lists_only,
            mail_only=args.mail_only,
            domain_filter=args.domain,
            account_filter=args.account,
            accounts_file=args.accounts_from_file,
            mail_sync_threshold=args.mail_sync_threshold,
            pipeline_mode=args.pipeline_mode,
            resume=args.resume
        )

    else:
        # No action specified, show help
        parser.print_help()
        return 0


if __name__ == '__main__':
    sys.exit(main())
