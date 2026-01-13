"""
Migration orchestrator for coordinating the full migration workflow.

This module provides the MigrationOrchestrator class which coordinates
all phases of the migration from Zimbra to Mailcow.
"""

import logging
from typing import Dict, Any, Optional
import traceback

from .domain_sync import DomainSync
from .account_sync import AccountSync
from .distribution_list_sync import DistributionListSync
from .mail_sync import MailSync
from ..sources.base import SourceAdapter
from ..destinations.base import DestinationAdapter
from ..db.state_manager import StateManager
from ..utils.logging import log_section
from ..exceptions import MigrationException

logger = logging.getLogger(__name__)


class MigrationOrchestrator:
    """
    Orchestrates the complete migration workflow from Zimbra to Mailcow.

    The orchestrator coordinates all migration phases:
    1. Discovery (domains, accounts, and distribution lists)
    2. Domain synchronization
    3. Account synchronization
    4. Distribution list synchronization
    5. Mail synchronization (optional)
    6. Report generation
    """

    def __init__(
        self,
        config: Dict[str, Any],
        state_manager: StateManager,
        zimbra: SourceAdapter,
        mailcow: DestinationAdapter,
        dry_run: bool = False,
        pipeline_mode: bool = False
    ):
        """
        Initialize Migration Orchestrator.

        Args:
            config: Full configuration dictionary
            state_manager: State manager for tracking progress
            zimbra: Zimbra source adapter
            mailcow: Mailcow destination adapter
            dry_run: If True, don't make actual changes
            pipeline_mode: If True, start mail sync as accounts are created
        """
        self.config = config
        self.state = state_manager
        self.zimbra = zimbra
        self.mailcow = mailcow
        self.dry_run = dry_run
        self.pipeline_mode = pipeline_mode

        # Extract relevant configuration
        self.migration_config = config.get('migration', {})
        self.filters = self.migration_config.get('filters', {})
        self.mail_sync_config = self.migration_config.get('mail_sync', {})

        # Initialize sync components
        self.domain_sync = DomainSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state_manager,
            dry_run=dry_run
        )

        self.account_sync = AccountSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state_manager,
            dry_run=dry_run
        )

        self.distribution_list_sync = DistributionListSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state_manager,
            dry_run=dry_run
        )

        self.mail_sync = MailSync(
            source=zimbra,
            destination=mailcow,
            state_manager=state_manager,
            config=self.mail_sync_config,
            dry_run=dry_run
        )

        # Migration run tracking
        self.run_id: Optional[int] = None

    def run(self) -> Dict[str, Any]:
        """
        Execute the full migration workflow.

        Returns:
            Dictionary with migration summary statistics

        Raises:
            MigrationException: If migration fails
        """
        log_section(logger, "STARTING MIGRATION RUN")

        try:
            # Start migration run tracking
            config_snapshot = {
                'dry_run': self.dry_run,
                'filters': self.filters,
                'mail_sync_enabled': self.mail_sync_config.get('enabled', True),
            }
            self.run_id = self.state.start_migration_run(
                dry_run=self.dry_run,
                config_snapshot=config_snapshot
            )
            logger.info(f"Started migration run ID: {self.run_id}")

            # Phase 1: Discovery
            log_section(logger, "PHASE 1: DISCOVERY", char='-')
            self._phase_discovery()

            # Phase 2: Domain Synchronization
            log_section(logger, "PHASE 2: DOMAIN SYNCHRONIZATION", char='-')
            domain_stats = self._phase_sync_domains()

            # Phase 3: Account Synchronization
            log_section(logger, "PHASE 3: ACCOUNT SYNCHRONIZATION", char='-')
            account_stats = self._phase_sync_accounts()

            # Phase 4: Distribution List Synchronization
            log_section(logger, "PHASE 4: DISTRIBUTION LIST SYNCHRONIZATION", char='-')
            dl_stats = self._phase_sync_distribution_lists()

            # Phase 5: Mail Synchronization (optional)
            mail_stats = {}
            if self.mail_sync_config.get('enabled', True):
                if self.pipeline_mode:
                    logger.info("Mail synchronization already started in pipeline mode, skipping separate phase 5")
                else:
                    log_section(logger, "PHASE 5: MAIL SYNCHRONIZATION", char='-')
                    mail_stats = self._phase_sync_mail()
            else:
                logger.info("Mail synchronization is disabled, skipping phase 5")

            # Phase 6: Report Generation
            log_section(logger, "PHASE 6: GENERATING REPORT", char='-')
            summary = self.generate_report()

            # Mark migration run as completed
            self.state.complete_migration_run(self.run_id, status='completed')

            log_section(logger, "MIGRATION RUN COMPLETED SUCCESSFULLY")

            return summary

        except Exception as e:
            logger.error(f"Migration run failed: {e}", exc_info=True)

            # Mark migration run as failed
            if self.run_id:
                self.state.complete_migration_run(self.run_id, status='failed')
                self.state.log_error(
                    entity_type='migration_run',
                    entity_name=f'run_{self.run_id}',
                    error_message=str(e),
                    traceback_str=traceback.format_exc(),
                    migration_run_id=self.run_id,
                    error_type='orchestration_error'
                )

            log_section(logger, "MIGRATION RUN FAILED", char='!')
            raise MigrationException(f"Migration run failed: {e}") from e

    def _phase_discovery(self) -> None:
        """
        Phase 1: Discover domains, accounts, and distribution lists from Zimbra.

        This phase connects to Zimbra and discovers all resources,
        storing them in the database for subsequent processing.
        """
        logger.info("Starting discovery phase...")

        try:
            # Discover domains
            self.discover_domains()

            # Discover accounts
            self.discover_accounts()

            # Discover distribution lists
            self.discover_distribution_lists()

            logger.info("Discovery phase completed successfully")

        except Exception as e:
            logger.error(f"Discovery phase failed: {e}")
            raise MigrationException(f"Failed to discover resources: {e}") from e

    def _phase_sync_domains(self) -> Dict[str, int]:
        """
        Phase 2: Synchronize domains from Zimbra to Mailcow.

        Returns:
            Dictionary with domain sync statistics
        """
        logger.info("Starting domain synchronization phase...")

        try:
            stats = self.domain_sync.sync_all(filters=self.filters)

            logger.info(
                f"Domain synchronization completed: "
                f"{stats['synced']} synced, "
                f"{stats['failed']} failed, "
                f"{stats['skipped']} skipped"
            )

            return stats

        except Exception as e:
            logger.error(f"Domain synchronization phase failed: {e}")
            raise MigrationException(f"Failed to synchronize domains: {e}") from e

    def _phase_sync_accounts(self) -> Dict[str, int]:
        """
        Phase 3: Synchronize accounts (mailboxes and aliases) from Zimbra to Mailcow.

        In pipeline mode, starts mail sync for accounts as they are created.

        Returns:
            Dictionary with account sync statistics
        """
        logger.info("Starting account synchronization phase...")

        try:
            if self.pipeline_mode:
                logger.info("Pipeline mode enabled - will sync mail as accounts are created")
                stats = self._sync_accounts_with_pipeline()
            else:
                stats = self.account_sync.sync_all(filters=self.filters)

            logger.info(
                f"Account synchronization completed: "
                f"{stats.get('synced', 0)} synced, "
                f"{stats.get('failed', 0)} failed, "
                f"{stats.get('skipped', 0)} skipped"
            )

            return stats

        except Exception as e:
            logger.error(f"Account synchronization phase failed: {e}")
            raise MigrationException(f"Failed to synchronize accounts: {e}") from e

    def _phase_sync_distribution_lists(self) -> Dict[str, int]:
        """
        Phase 4: Synchronize distribution lists from Zimbra to Mailcow.

        Returns:
            Dictionary with distribution list sync statistics
        """
        logger.info("Starting distribution list synchronization phase...")

        try:
            stats = self.distribution_list_sync.sync_all(filters=self.filters)

            logger.info(
                f"Distribution list synchronization completed: "
                f"{stats['synced']} synced, "
                f"{stats['failed']} failed, "
                f"{stats['skipped']} skipped"
            )

            return stats

        except Exception as e:
            logger.error(f"Distribution list synchronization phase failed: {e}")
            raise MigrationException(f"Failed to synchronize distribution lists: {e}") from e

    def _phase_sync_mail(self) -> Dict[str, int]:
        """
        Phase 5: Synchronize mail data using IMAP sync.

        Returns:
            Dictionary with mail sync statistics
        """
        logger.info("Starting mail synchronization phase...")

        try:
            stats = self.mail_sync.sync_all()

            logger.info(
                f"Mail synchronization completed: "
                f"{stats.get('synced', 0)} synced, "
                f"{stats.get('failed', 0)} failed, "
                f"{stats.get('skipped', 0)} skipped"
            )

            return stats

        except Exception as e:
            logger.error(f"Mail synchronization phase failed: {e}")
            raise MigrationException(f"Failed to synchronize mail: {e}") from e

    def discover_domains(self) -> None:
        """
        Discover all domains from Zimbra and store in database.

        Applies configured filters to exclude specific domains.
        """
        logger.info("Discovering domains from Zimbra...")

        try:
            # Get all domains from Zimbra
            all_domains = self.zimbra.get_all_domains()
            logger.info(f"Found {len(all_domains)} domains in Zimbra")

            # Apply exclusion filters
            exclude_domains = self.filters.get('exclude_domains', [])
            filtered_domains = [
                domain for domain in all_domains
                if domain not in exclude_domains
            ]

            if len(filtered_domains) < len(all_domains):
                excluded_count = len(all_domains) - len(filtered_domains)
                logger.info(f"Filtered out {excluded_count} excluded domains")

            # Upsert domains to database
            for domain in filtered_domains:
                try:
                    # Get basic details from Zimbra
                    zimbra_details = self.zimbra.get_domain_details(domain)

                    # Prepare domain data for database
                    domain_data = {
                        'domain_name': domain,
                        'zimbra_id': zimbra_details.get('zimbraId'),
                        'zimbra_data': zimbra_details,
                        'status': 'pending'
                    }

                    # Upsert to database
                    self.state.upsert_domain(domain_data)
                    logger.debug(f"Discovered domain: {domain}")

                except Exception as e:
                    logger.error(f"Failed to discover domain {domain}: {e}")
                    # Log error but continue with other domains
                    self.state.log_error(
                        entity_type='domain',
                        entity_name=domain,
                        error_message=str(e),
                        migration_run_id=self.run_id,
                        error_type='discovery_error'
                    )

            logger.info(f"Successfully discovered {len(filtered_domains)} domains")

        except Exception as e:
            logger.error(f"Failed to discover domains: {e}")
            raise MigrationException(f"Domain discovery failed: {e}") from e

    def discover_accounts(self) -> None:
        """
        Discover all accounts from Zimbra and store in database.

        Applies configured filters to exclude specific accounts.
        """
        logger.info("Discovering accounts from Zimbra...")

        try:
            # Get all accounts from Zimbra
            all_accounts = self.zimbra.get_all_accounts()
            logger.info(f"Found {len(all_accounts)} accounts in Zimbra")

            # Apply exclusion filters
            exclude_accounts = self.filters.get('exclude_accounts', [])
            filtered_accounts = [
                account for account in all_accounts
                if account not in exclude_accounts
            ]

            if len(filtered_accounts) < len(all_accounts):
                excluded_count = len(all_accounts) - len(filtered_accounts)
                logger.info(f"Filtered out {excluded_count} excluded accounts")

            # Upsert accounts to database
            for email in filtered_accounts:
                try:
                    # Extract domain from email
                    if '@' not in email:
                        logger.warning(f"Invalid email format: {email}")
                        continue

                    domain = email.split('@', 1)[1]

                    # Get account details from Zimbra
                    zimbra_details = self.zimbra.get_account_details(email)

                    # Get password hash from account details (no separate call needed)
                    password_info = {'hash': None, 'scheme': None}
                    try:
                        password_info = self.zimbra.get_account_password(email, zimbra_details)
                    except Exception as e:
                        logger.warning(f"Could not get password for {email}: {e}")

                    # Prepare account data for database
                    account_data = {
                        'email': email,
                        'domain_name': domain,
                        'zimbra_id': zimbra_details.get('zimbraId'),
                        'password_hash': password_info.get('hash'),
                        'password_scheme': password_info.get('scheme'),
                        'zimbra_data': zimbra_details,
                        'status': 'pending'
                    }

                    # Upsert to database
                    self.state.upsert_account(account_data)
                    logger.debug(f"Discovered account: {email}")

                except Exception as e:
                    logger.error(f"Failed to discover account {email}: {e}")
                    # Log error but continue with other accounts
                    self.state.log_error(
                        entity_type='account',
                        entity_name=email,
                        error_message=str(e),
                        migration_run_id=self.run_id,
                        error_type='discovery_error'
                    )

            logger.info(f"Successfully discovered {len(filtered_accounts)} accounts")

        except Exception as e:
            logger.error(f"Failed to discover accounts: {e}")
            raise MigrationException(f"Account discovery failed: {e}") from e

    def discover_distribution_lists(self) -> None:
        """
        Discover all distribution lists from Zimbra and store in database.

        Applies configured filters to exclude specific domains.
        """
        logger.info("Discovering distribution lists from Zimbra...")

        try:
            # Get all distribution lists from Zimbra
            all_dls = self.zimbra.get_all_distribution_lists()
            logger.info(f"Found {len(all_dls)} distribution lists in Zimbra")

            # Apply exclusion filters (by domain)
            exclude_domains = self.filters.get('exclude_domains', [])
            filtered_dls = []
            for dl_email in all_dls:
                if '@' not in dl_email:
                    logger.warning(f"Invalid DL email format: {dl_email}")
                    continue

                domain = dl_email.split('@', 1)[1]
                if domain not in exclude_domains:
                    filtered_dls.append(dl_email)

            if len(filtered_dls) < len(all_dls):
                excluded_count = len(all_dls) - len(filtered_dls)
                logger.info(f"Filtered out {excluded_count} DLs in excluded domains")

            # Upsert distribution lists to database
            for dl_email in filtered_dls:
                try:
                    domain = dl_email.split('@', 1)[1]

                    # Get DL details from Zimbra
                    zimbra_details = self.zimbra.get_distribution_list_details(dl_email)

                    # Get member list
                    members = self.zimbra.get_distribution_list_members(dl_email)

                    # Check if dynamic DL
                    is_dynamic = self.zimbra.is_dynamic_distribution_list(zimbra_details)

                    # Prepare DL data for database
                    dl_data = {
                        'dl_email': dl_email,
                        'domain_name': domain,
                        'is_dynamic': is_dynamic,
                        'members': members,
                        'member_count': len(members),
                        'zimbra_data': zimbra_details,
                        'status': 'pending'
                    }

                    # Upsert to database
                    self.state.upsert_distribution_list(dl_data)
                    logger.debug(f"Discovered distribution list: {dl_email} ({len(members)} members, dynamic={is_dynamic})")

                except Exception as e:
                    logger.error(f"Failed to discover distribution list {dl_email}: {e}")
                    # Log error but continue with other DLs
                    self.state.log_error(
                        entity_type='distribution_list',
                        entity_name=dl_email,
                        error_message=str(e),
                        migration_run_id=self.run_id,
                        error_type='discovery_error'
                    )

            logger.info(f"Successfully discovered {len(filtered_dls)} distribution lists")

        except Exception as e:
            logger.error(f"Failed to discover distribution lists: {e}")
            raise MigrationException(f"Distribution list discovery failed: {e}") from e

    def _sync_accounts_with_pipeline(self) -> Dict[str, int]:
        """
        Synchronize accounts with pipeline mode - start mail sync as accounts are created.

        This method syncs accounts and immediately queues mail sync jobs for successfully
        created accounts, allowing parallel processing.

        Returns:
            Dictionary with account sync statistics
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import threading

        logger.info("Starting account synchronization with pipeline mode")

        # Get pending accounts
        if self.filters is None:
            filters = {}
        else:
            filters = self.filters

        exclude_accounts = filters.get('exclude_accounts', [])
        exclude_domains = filters.get('exclude_domains', [])
        include_accounts = filters.get('include_accounts', [])
        include_domains = filters.get('include_domains', [])

        pending_accounts = self.state.get_pending_accounts()
        logger.info(f"Found {len(pending_accounts)} pending accounts")

        stats = {'synced': 0, 'failed': 0, 'skipped': 0}
        mail_sync_queue = []
        mail_sync_lock = threading.Lock()

        # Process accounts and queue mail sync
        for account_state in pending_accounts:
            email = account_state['email']
            domain = account_state['domain_name']

            # Apply filters (same as regular account sync)
            if include_accounts and email not in include_accounts:
                logger.debug(f"Skipping {email}: not in include_accounts list")
                stats['skipped'] += 1
                continue

            if include_domains and domain not in include_domains:
                logger.debug(f"Skipping {email}: domain {domain} not in include_domains list")
                stats['skipped'] += 1
                continue

            if email in exclude_accounts:
                logger.info(f"Skipping excluded account: {email}")
                stats['skipped'] += 1
                continue

            if domain in exclude_domains:
                logger.info(f"Skipping account {email} (domain {domain} is excluded)")
                stats['skipped'] += 1
                continue

            try:
                # Sync the account
                self.account_sync.sync_account(account_state)
                stats['synced'] += 1
                logger.info(f"Successfully synced account: {email}")

                # Queue for mail sync
                with mail_sync_lock:
                    mail_sync_queue.append(account_state)
                    logger.debug(f"Queued {email} for mail sync")

            except Exception as e:
                logger.error(f"Failed to sync account {email}: {e}")
                self.state.mark_account_failed(email, str(e))
                self.state.log_error('account', email, str(e))
                stats['failed'] += 1

        logger.info(
            f"Account sync completed: {stats['synced']} synced, "
            f"{stats['failed']} failed, {stats['skipped']} skipped"
        )

        # Now start mail sync for queued accounts
        if mail_sync_queue and self.mail_sync_config.get('enabled', True):
            logger.info(f"Starting mail sync for {len(mail_sync_queue)} accounts in pipeline mode")

            # Start mail sync in parallel using the MailSync component
            mail_workers = self.mail_sync_config.get('concurrent', {}).get('mail_sync', 3)

            with ThreadPoolExecutor(max_workers=mail_workers) as executor:
                # Submit mail sync jobs
                future_to_email = {
                    executor.submit(self.mail_sync.sync_mail, account): account['email']
                    for account in mail_sync_queue
                }

                # Process results as they complete
                mail_synced = 0
                mail_failed = 0
                for future in as_completed(future_to_email):
                    email = future_to_email[future]
                    try:
                        result = future.result()
                        if result.get('success'):
                            mail_synced += 1
                            logger.info(f"Mail sync completed for {email}")
                        else:
                            mail_failed += 1
                            logger.error(f"Mail sync failed for {email}: {result.get('error')}")
                    except Exception as e:
                        mail_failed += 1
                        logger.error(f"Mail sync exception for {email}: {e}")

            logger.info(
                f"Pipeline mail sync completed: {mail_synced} synced, {mail_failed} failed"
            )

        return stats

    def generate_report(self) -> Dict[str, Any]:
        """
        Generate and log a formatted migration summary report.

        Returns:
            Dictionary with migration statistics
        """
        logger.info("Generating migration summary report...")

        try:
            # Get summary from state manager
            summary = self.state.get_migration_summary()

            # Log formatted report
            log_section(logger, "MIGRATION SUMMARY REPORT", char='=')

            # Domains
            domain_stats = summary.get('domains', {})
            logger.info("DOMAINS:")
            logger.info(f"  Total:     {domain_stats.get('total', 0)}")
            logger.info(f"  Created:   {domain_stats.get('created', 0)}")
            logger.info(f"  Pending:   {domain_stats.get('pending', 0)}")
            logger.info(f"  Failed:    {domain_stats.get('failed', 0)}")
            logger.info(f"  Skipped:   {domain_stats.get('skipped', 0)}")
            logger.info("")

            # Accounts
            account_stats = summary.get('accounts', {})
            logger.info("ACCOUNTS:")
            logger.info(f"  Total:     {account_stats.get('total', 0)}")
            logger.info(f"  Created:   {account_stats.get('created', 0)}")
            logger.info(f"  Synced:    {account_stats.get('synced', 0)}")
            logger.info(f"  Pending:   {account_stats.get('pending', 0)}")
            logger.info(f"  Failed:    {account_stats.get('failed', 0)}")
            logger.info(f"  Skipped:   {account_stats.get('skipped', 0)}")
            logger.info("")

            # Aliases
            alias_stats = summary.get('aliases', {})
            logger.info("ALIASES:")
            logger.info(f"  Total:     {alias_stats.get('total', 0)}")
            logger.info(f"  Created:   {alias_stats.get('created', 0)}")
            logger.info(f"  Pending:   {alias_stats.get('pending', 0)}")
            logger.info(f"  Failed:    {alias_stats.get('failed', 0)}")
            logger.info(f"  Skipped:   {alias_stats.get('skipped', 0)}")
            logger.info("")

            # Distribution Lists
            dl_stats = summary.get('distribution_lists', {})
            logger.info("DISTRIBUTION LISTS:")
            logger.info(f"  Total:     {dl_stats.get('total', 0)}")
            logger.info(f"  Created:   {dl_stats.get('created', 0)}")
            logger.info(f"  Pending:   {dl_stats.get('pending', 0)}")
            logger.info(f"  Failed:    {dl_stats.get('failed', 0)}")
            logger.info(f"  Skipped:   {dl_stats.get('skipped', 0)}")
            if dl_stats.get('dynamic', 0) > 0:
                logger.warning(f"  Dynamic:   {dl_stats.get('dynamic', 0)} (require manual setup)")
            logger.info("")

            # Mail sync jobs (if enabled)
            if self.mail_sync_config.get('enabled', True):
                sync_job_stats = summary.get('sync_jobs', {})
                logger.info("MAIL SYNC JOBS:")
                logger.info(f"  Total:            {sync_job_stats.get('total', 0)}")
                logger.info(f"  Completed:        {sync_job_stats.get('completed', 0)}")
                logger.info(f"  Failed:           {sync_job_stats.get('failed', 0)}")
                logger.info(f"  Running:          {sync_job_stats.get('running', 0)}")
                logger.info(f"  Queued:           {sync_job_stats.get('queued', 0)}")

                total_messages = sync_job_stats.get('total_messages', 0)
                total_bytes = sync_job_stats.get('total_bytes', 0)
                if total_messages:
                    logger.info(f"  Messages synced:  {total_messages:,}")
                if total_bytes:
                    # Convert bytes to MB/GB for readability
                    if total_bytes > 1024 * 1024 * 1024:
                        size_gb = total_bytes / (1024 * 1024 * 1024)
                        logger.info(f"  Data transferred: {size_gb:.2f} GB")
                    else:
                        size_mb = total_bytes / (1024 * 1024)
                        logger.info(f"  Data transferred: {size_mb:.2f} MB")
                logger.info("")

            # Errors
            error_stats = summary.get('errors', {})
            total_errors = error_stats.get('total_errors', 0)
            unresolved_errors = error_stats.get('unresolved', 0)

            if total_errors > 0:
                logger.warning("ERRORS:")
                logger.warning(f"  Total errors:     {total_errors}")
                logger.warning(f"  Unresolved:       {unresolved_errors}")
                logger.warning("")
            else:
                logger.info("No errors encountered during migration!")
                logger.info("")

            log_section(logger, "END OF REPORT", char='=')

            return summary

        except Exception as e:
            logger.error(f"Failed to generate report: {e}")
            # Return empty summary on error
            return {
                'domains': {},
                'accounts': {},
                'aliases': {},
                'sync_jobs': {},
                'errors': {}
            }
