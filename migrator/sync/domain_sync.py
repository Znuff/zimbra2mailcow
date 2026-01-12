"""
Domain synchronization logic.

Handles migrating domains from Zimbra to Mailcow.
"""

import logging
from typing import Dict, Any, List

from ..sources.base import SourceAdapter
from ..destinations.base import DestinationAdapter
from ..db.state_manager import StateManager
from ..exceptions import MigrationException

logger = logging.getLogger(__name__)


class DomainSync:
    """Handles domain migration logic."""

    def __init__(self, source: SourceAdapter, destination: DestinationAdapter,
                 state_manager: StateManager, dry_run: bool = False):
        """
        Initialize DomainSync.

        Args:
            source: Source system adapter
            destination: Destination system adapter
            state_manager: State manager for tracking progress
            dry_run: If True, don't make actual changes
        """
        self.source = source
        self.destination = destination
        self.state = state_manager
        self.dry_run = dry_run

    def sync_all(self, filters: Dict[str, Any] = None) -> Dict[str, int]:
        """
        Synchronize all pending domains.

        Args:
            filters: Optional filters (exclude_domains list)

        Returns:
            Dictionary with statistics (synced, failed, skipped)
        """
        if filters is None:
            filters = {}

        exclude_domains = filters.get('exclude_domains', [])

        pending_domains = self.state.get_pending_domains()
        logger.info(f"Found {len(pending_domains)} domains to sync")

        stats = {'synced': 0, 'failed': 0, 'skipped': 0}

        for domain_state in pending_domains:
            domain_name = domain_state['domain_name']

            # Check if domain is excluded
            if domain_name in exclude_domains:
                logger.info(f"Skipping excluded domain: {domain_name}")
                stats['skipped'] += 1
                continue

            try:
                self.sync_domain(domain_state)
                stats['synced'] += 1
            except Exception as e:
                logger.error(f"Failed to sync domain {domain_name}: {e}")
                self.state.mark_domain_failed(domain_name, str(e))
                self.state.log_error('domain', domain_name, str(e))
                stats['failed'] += 1

        logger.info(f"Domain sync complete: {stats['synced']} synced, {stats['failed']} failed, {stats['skipped']} skipped")
        return stats

    def sync_domain(self, domain_state: Dict[str, Any]) -> None:
        """
        Synchronize a single domain.

        Args:
            domain_state: Domain state dictionary from database

        Raises:
            MigrationException: If domain sync fails
        """
        domain_name = domain_state['domain_name']
        logger.info(f"Syncing domain: {domain_name}")

        try:
            # Get full details from Zimbra
            zimbra_details = self.source.get_domain_details(domain_name)
            logger.debug(f"Retrieved Zimbra details for domain: {domain_name}")

            # Check if already exists in Mailcow
            if self.destination.domain_exists(domain_name):
                logger.info(f"Domain {domain_name} already exists in Mailcow")
                mailcow_data = self.destination.get_domain(domain_name)
                self.state.mark_domain_created(domain_name, mailcow_data)
                return

            if self.dry_run:
                logger.info(f"[DRY RUN] Would create domain: {domain_name}")
                return

            # Map Zimbra attributes to Mailcow format
            mailcow_attributes = self._map_domain_attributes(zimbra_details)

            # Create in Mailcow
            mailcow_data = self.destination.create_domain(domain_name, mailcow_attributes)

            # Update state
            self.state.mark_domain_created(domain_name, mailcow_data)
            logger.info(f"Successfully synced domain: {domain_name}")

        except Exception as e:
            logger.error(f"Error syncing domain {domain_name}: {e}", exc_info=True)
            raise MigrationException(f"Failed to sync domain {domain_name}: {e}")

    def _map_domain_attributes(self, zimbra_attrs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map Zimbra domain attributes to Mailcow format.

        Args:
            zimbra_attrs: Zimbra domain attributes

        Returns:
            Mailcow domain attributes
        """
        mailcow_attrs = {
            'active': 1,  # Always active
            'quota': 10240,  # 10GB default total quota
            'mailboxes': 100,  # Default max mailboxes
            'maxquota': 10240,  # Max quota per mailbox
            'restart_sogo': 1
        }

        # Try to extract quota from Zimbra
        # zimbraDomainMaxAccounts -> maxquota
        if 'zimbraDomainMaxAccounts' in zimbra_attrs:
            try:
                max_accounts = int(zimbra_attrs['zimbraDomainMaxAccounts'])
                mailcow_attrs['mailboxes'] = max_accounts
            except (ValueError, TypeError):
                pass

        # zimbraMailQuota -> quota (convert from bytes to MB if needed)
        if 'zimbraMailQuota' in zimbra_attrs:
            try:
                quota_bytes = int(zimbra_attrs['zimbraMailQuota'])
                quota_mb = quota_bytes // (1024 * 1024)
                mailcow_attrs['quota'] = quota_mb
                mailcow_attrs['maxquota'] = quota_mb
            except (ValueError, TypeError):
                pass

        # zimbraDomainStatus -> active
        if 'zimbraDomainStatus' in zimbra_attrs:
            status = zimbra_attrs['zimbraDomainStatus']
            mailcow_attrs['active'] = 1 if status == 'active' else 0

        return mailcow_attrs
