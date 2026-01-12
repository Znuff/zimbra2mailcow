"""
Migration execution command.

Handles the main migration process with various modes and options.
"""

import logging
import traceback
from typing import Optional

from ..config.loader import ConfigLoader
from ..db.state_manager import StateManager
from ..sources.zimbra import ZimbraSource
from ..destinations.mailcow import MailcowDestination
from ..sync.domain_sync import DomainSync
from ..sync.orchestrator import MigrationOrchestrator
from ..sync.account_sync import AccountSync
from ..sync.distribution_list_sync import DistributionListSync
from ..sync.mail_sync import MailSync
from ..utils.logging import setup_logging, get_logger
from ..exceptions import ConfigurationError
from .utils import (
    print_success,
    print_error,
    print_warning,
    print_info,
    load_accounts_from_file
)

logger = None  # Will be initialized after logging setup


class MigrateCommand:
    """Handles migration execution operations."""

    @staticmethod
    def execute(
        config_path: str,
        dry_run: bool = False,
        domains_only: bool = False,
        accounts_only: bool = False,
        distribution_lists_only: bool = False,
        mail_only: bool = False,
        domain_filter: Optional[str] = None,
        account_filter: Optional[str] = None,
        accounts_file: Optional[str] = None,
        mail_sync_threshold: Optional[int] = None,
        pipeline_mode: bool = False,
        resume: bool = False
    ) -> int:
        """
        Run the migration process.

        Args:
            config_path: Path to configuration file
            dry_run: If True, don't make actual changes
            domains_only: If True, only migrate domains
            accounts_only: If True, only migrate accounts
            distribution_lists_only: If True, only migrate distribution lists
            mail_only: If True, only sync mail
            domain_filter: If specified, only migrate this domain
            account_filter: If specified, only migrate this account
            accounts_file: If specified, load accounts from file
            mail_sync_threshold: Override max message threshold for mail sync
            pipeline_mode: Start mail sync as accounts are created
            resume: If True, resume from previous state

        Returns:
            Exit code (0 for success)
        """
        global logger

        try:
            # Load configuration
            print_info("Loading configuration...")
            loader = ConfigLoader(config_path)
            config = loader.load()

            # Setup logging
            if logger is None:
                setup_logging(config['logging'])
                logger = get_logger(__name__)

            logger.info("=" * 60)
            logger.info("Starting Zimbra to Mailcow Migration")
            logger.info("=" * 60)

            if dry_run:
                logger.warning("DRY RUN MODE - No changes will be made")
                print_warning("\nDRY RUN MODE - No changes will be made\n")

            # Initialize database connection
            db_path = config['database']['path']
            state = StateManager(db_path)
            state.connect()

            # Check if database is initialized
            try:
                state.get_migration_summary()
            except Exception:
                logger.error("Database not initialized. Run with --init-db first.")
                print_error("Database not initialized. Run with --init-db first.")
                state.disconnect()
                return 1

            # Start migration run tracking
            run_id = state.start_migration_run(dry_run=dry_run, config_snapshot=config)
            logger.info(f"Migration run ID: {run_id}")

            # Create adapters
            logger.info("Connecting to Zimbra...")
            zimbra = ZimbraSource(config['zimbra'])
            zimbra.connect()

            logger.info("Connecting to Mailcow...")
            mailcow = MailcowDestination(config['mailcow'])

            try:
                # Build filters from CLI arguments and config
                filters = config['migration'].get('filters', {}).copy()

                # Handle account filtering from CLI
                include_accounts = None
                if account_filter:
                    include_accounts = [account_filter]
                    logger.info(f"Filtering to single account: {account_filter}")
                elif accounts_file:
                    include_accounts = load_accounts_from_file(accounts_file, logger)
                    logger.info(f"Filtering to {len(include_accounts)} accounts from file")

                # Add include_accounts to filters if specified
                if include_accounts:
                    filters['include_accounts'] = include_accounts

                # Override mail sync threshold if specified
                if mail_sync_threshold is not None:
                    config['migration']['mail_sync']['max_messages_threshold'] = mail_sync_threshold
                    logger.info(f"Overriding mail sync threshold to {mail_sync_threshold}")

                # Determine migration mode
                use_full_orchestrator = not (
                    domains_only or accounts_only or distribution_lists_only or
                    mail_only or account_filter or accounts_file
                )

                if use_full_orchestrator and not resume:
                    # Use full orchestrator for complete migration
                    return MigrateCommand._run_full_migration(
                        config, state, zimbra, mailcow, dry_run, pipeline_mode
                    )
                else:
                    # Manual mode - run specific phases
                    return MigrateCommand._run_manual_migration(
                        config, state, zimbra, mailcow, run_id, filters,
                        dry_run, domains_only, accounts_only, distribution_lists_only,
                        mail_only, domain_filter, include_accounts, mail_sync_threshold,
                        resume
                    )

            finally:
                # Cleanup
                zimbra.disconnect()
                state.disconnect()

        except ConfigurationError as e:
            print_error(f"Configuration error: {e}")
            if logger:
                logger.error(f"Configuration error: {e}")
            return 1

        except KeyboardInterrupt:
            print_warning("\n\nMigration interrupted by user")
            if logger:
                logger.warning("Migration interrupted by user")
            return 130

        except Exception as e:
            print_error(f"Migration failed: {e}")
            if logger:
                logger.error(f"Migration failed: {e}", exc_info=True)
            traceback.print_exc()
            return 1

    @staticmethod
    def _run_full_migration(
        config: dict,
        state: StateManager,
        zimbra: ZimbraSource,
        mailcow,
        dry_run: bool,
        pipeline_mode: bool
    ) -> int:
        """
        Run full migration using the orchestrator.

        Args:
            config: Configuration dictionary
            state: State manager
            zimbra: Zimbra source adapter
            mailcow: Mailcow destination adapter
            dry_run: If True, don't make actual changes
            pipeline_mode: Start mail sync as accounts are created

        Returns:
            Exit code (0 for success)
        """
        logger.info("Using MigrationOrchestrator for full migration")
        if pipeline_mode:
            print_info("\nRunning full migration workflow with pipeline mode...\n")
        else:
            print_info("\nRunning full migration workflow...\n")

        orchestrator = MigrationOrchestrator(
            config=config,
            state_manager=state,
            zimbra=zimbra,
            mailcow=mailcow,
            dry_run=dry_run,
            pipeline_mode=pipeline_mode
        )

        summary = orchestrator.run()

        logger.info("Full migration completed")
        print_success("\nMigration completed successfully!")

        # Print summary
        print_info("\n--- Migration Summary ---")
        domains = summary.get('domains', {})
        print_info(f"Domains: {domains.get('created', 0)} created, "
                  f"{domains.get('failed', 0)} failed")

        accounts = summary.get('accounts', {})
        print_info(f"Accounts: {accounts.get('created', 0)} created, "
                  f"{accounts.get('failed', 0)} failed")

        dls = summary.get('distribution_lists', {})
        if dls and dls.get('total', 0) > 0:
            print_info(f"Distribution Lists: {dls.get('created', 0)} created, "
                      f"{dls.get('failed', 0)} failed")

        sync_jobs = summary.get('sync_jobs', {})
        if sync_jobs.get('total', 0) > 0:
            print_info(f"Mail Sync: {sync_jobs.get('completed', 0)} completed, "
                      f"{sync_jobs.get('failed', 0)} failed")

        return 0

    @staticmethod
    def _run_manual_migration(
        config: dict,
        state: StateManager,
        zimbra: ZimbraSource,
        mailcow,
        run_id: int,
        filters: dict,
        dry_run: bool,
        domains_only: bool,
        accounts_only: bool,
        distribution_lists_only: bool,
        mail_only: bool,
        domain_filter: Optional[str],
        include_accounts: Optional[list],
        mail_sync_threshold: Optional[int],
        resume: bool
    ) -> int:
        """
        Run manual migration with specific phases.

        Args:
            config: Configuration dictionary
            state: State manager
            zimbra: Zimbra source adapter
            mailcow: Mailcow destination adapter
            run_id: Migration run ID
            filters: Migration filters
            dry_run: If True, don't make actual changes
            domains_only: If True, only migrate domains
            accounts_only: If True, only migrate accounts
            distribution_lists_only: If True, only migrate distribution lists
            mail_only: If True, only sync mail
            domain_filter: If specified, only migrate this domain
            include_accounts: List of accounts to include
            mail_sync_threshold: Override max message threshold
            resume: If True, resume from previous state

        Returns:
            Exit code (0 for success)
        """
        # Discover domains if not resuming
        if not resume and not accounts_only and not distribution_lists_only and not mail_only:
            MigrateCommand._discover_domains(config, state, zimbra)

        # Migrate domains
        if not accounts_only and not distribution_lists_only and not mail_only:
            MigrateCommand._migrate_domains(
                zimbra, mailcow, state, run_id, filters, domain_filter, dry_run
            )

        # Migrate accounts
        if not domains_only and not distribution_lists_only and not mail_only:
            MigrateCommand._migrate_accounts(
                zimbra, mailcow, state, run_id, filters, dry_run
            )

        # Migrate distribution lists
        if not domains_only and not accounts_only and not mail_only:
            MigrateCommand._migrate_distribution_lists(
                zimbra, mailcow, state, run_id, filters, dry_run
            )

        # Sync mail
        if not domains_only and not accounts_only and not distribution_lists_only:
            MigrateCommand._sync_mail(
                config, state, run_id, include_accounts, domain_filter,
                mail_sync_threshold, dry_run
            )

        # Complete migration run
        state.complete_migration_run(run_id, status='completed')
        logger.info("Migration completed successfully")
        print_success("\nMigration completed successfully!")

        return 0

    @staticmethod
    def _discover_domains(config: dict, state: StateManager, zimbra: ZimbraSource) -> None:
        """Discover all domains from Zimbra and store in database."""
        logger.info("Discovering domains from Zimbra...")

        try:
            domains = zimbra.get_all_domains()
            logger.info(f"Found {len(domains)} domains in Zimbra")

            filters = config['migration'].get('filters', {})
            exclude_domains = filters.get('exclude_domains', [])

            for domain in domains:
                if domain in exclude_domains:
                    logger.info(f"Skipping excluded domain: {domain}")
                    continue

                # Get domain details
                zimbra_details = zimbra.get_domain_details(domain)

                # Store in database
                state.upsert_domain({
                    'domain_name': domain,
                    'zimbra_id': zimbra_details.get('zimbraId'),
                    'zimbra_data': zimbra_details,
                    'status': 'pending'
                })

            logger.info(f"Stored {len(domains)} domains in database")

        except Exception as e:
            logger.error(f"Failed to discover domains: {e}", exc_info=True)
            raise

    @staticmethod
    def _migrate_domains(
        zimbra: ZimbraSource,
        mailcow,
        state: StateManager,
        run_id: int,
        filters: dict,
        domain_filter: Optional[str],
        dry_run: bool
    ) -> None:
        """Migrate domains from Zimbra to Mailcow."""
        logger.info("Starting domain migration...")
        print_info("\nMigrating domains...")

        domain_sync = DomainSync(zimbra, mailcow, state, dry_run=dry_run)

        domain_filters = filters.copy()
        if domain_filter:
            # Override filters to only include specified domain
            domain_filters = {'exclude_domains': []}

        domain_stats = domain_sync.sync_all(domain_filters)

        logger.info(f"Domain migration complete: {domain_stats}")
        print_success(f"Domains: {domain_stats['synced']} migrated, "
                    f"{domain_stats['failed']} failed, "
                    f"{domain_stats['skipped']} skipped")

        # Update run stats
        state.update_migration_run_stats(run_id, {
            'total_domains': domain_stats['synced'] + domain_stats['failed'] + domain_stats['skipped']
        })

    @staticmethod
    def _migrate_accounts(
        zimbra: ZimbraSource,
        mailcow,
        state: StateManager,
        run_id: int,
        filters: dict,
        dry_run: bool
    ) -> None:
        """Migrate accounts from Zimbra to Mailcow."""
        logger.info("Starting account migration...")
        print_info("\nMigrating accounts...")

        account_sync = AccountSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state,
            dry_run=dry_run
        )

        account_stats = account_sync.sync_all(filters=filters)

        logger.info(f"Account migration complete: {account_stats}")
        print_success(f"Accounts: {account_stats.get('synced', 0)} migrated, "
                    f"{account_stats.get('failed', 0)} failed, "
                    f"{account_stats.get('skipped', 0)} skipped")

        # Update run stats
        state.update_migration_run_stats(run_id, {
            'total_accounts': account_stats.get('synced', 0) + account_stats.get('failed', 0) + account_stats.get('skipped', 0)
        })

    @staticmethod
    def _migrate_distribution_lists(
        zimbra: ZimbraSource,
        mailcow,
        state: StateManager,
        run_id: int,
        filters: dict,
        dry_run: bool
    ) -> None:
        """Migrate distribution lists from Zimbra to Mailcow."""
        logger.info("Starting distribution list migration...")
        print_info("\nMigrating distribution lists...")

        dl_sync = DistributionListSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state,
            dry_run=dry_run
        )

        dl_stats = dl_sync.sync_all(filters=filters)

        logger.info(f"Distribution list migration complete: {dl_stats}")
        print_success(f"Distribution Lists: {dl_stats['synced']} migrated, "
                    f"{dl_stats['failed']} failed, "
                    f"{dl_stats['skipped']} skipped")

        # Update run stats
        state.update_migration_run_stats(run_id, {
            'total_distribution_lists': dl_stats['synced'] + dl_stats['failed'] + dl_stats['skipped']
        })

    @staticmethod
    def _sync_mail(
        config: dict,
        state: StateManager,
        run_id: int,
        include_accounts: Optional[list],
        domain_filter: Optional[str],
        mail_sync_threshold: Optional[int],
        dry_run: bool
    ) -> None:
        """Sync mail content via imapsync."""
        logger.info("Starting mail synchronization...")
        print_info("\nSynchronizing mail...")

        # Build mail sync config
        mail_sync_config = config['migration']['mail_sync'].copy()
        mail_sync_config['zimbra'] = config['zimbra']
        mail_sync_config['mailcow'] = config['mailcow']
        mail_sync_config['migration'] = config['migration']

        mail_sync = MailSync(
            config=config,
            state_manager=state,
            dry_run=dry_run
        )

        # Build mail filters
        mail_filters = {}
        if include_accounts:
            mail_filters['include_accounts'] = include_accounts
        if domain_filter:
            mail_filters['include_domains'] = [domain_filter]
        if mail_sync_threshold is not None:
            mail_filters['max_messages_threshold'] = mail_sync_threshold

        mail_stats = mail_sync.sync_all(filters=mail_filters)

        logger.info(f"Mail sync complete: {mail_stats}")
        print_success(f"Mail: {mail_stats.get('synced', 0)} synced, "
                    f"{mail_stats.get('failed', 0)} failed, "
                    f"{mail_stats.get('skipped', 0)} skipped")

        # Update run stats
        state.update_migration_run_stats(run_id, {
            'total_mail_jobs': mail_stats.get('synced', 0) + mail_stats.get('failed', 0)
        })
