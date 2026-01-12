"""
Distribution list synchronization logic.

Handles migrating distribution lists from Zimbra to Mailcow as multi-recipient aliases.
"""

import logging
from typing import Dict, Any, List

from ..sources.base import SourceAdapter
from ..destinations.base import DestinationAdapter
from ..db.state_manager import StateManager
from ..exceptions import MigrationException

logger = logging.getLogger(__name__)


class DistributionListSync:
    """Handles distribution list migration logic."""

    def __init__(self, source: SourceAdapter, destination: DestinationAdapter,
                 state_manager: StateManager, dry_run: bool = False):
        """
        Initialize DistributionListSync.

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
        Synchronize all pending distribution lists.

        Args:
            filters: Optional filters (exclude_domains list)

        Returns:
            Dictionary with statistics (synced, failed, skipped)
        """
        if filters is None:
            filters = {}

        exclude_domains = filters.get('exclude_domains', [])

        pending_dls = self.state.get_pending_distribution_lists()
        logger.info(f"Found {len(pending_dls)} distribution lists to sync")

        stats = {'synced': 0, 'failed': 0, 'skipped': 0}

        for dl_state in pending_dls:
            dl_email = dl_state['dl_email']
            domain_name = dl_state['domain_name']

            # Check if domain is excluded
            if domain_name in exclude_domains:
                logger.info(f"Skipping DL in excluded domain: {dl_email}")
                stats['skipped'] += 1
                continue

            try:
                self.sync_distribution_list(dl_state)
                stats['synced'] += 1
            except Exception as e:
                logger.error(f"Failed to sync distribution list {dl_email}: {e}")
                self.state.mark_distribution_list_failed(dl_email, str(e))
                self.state.log_error('distribution_list', dl_email, str(e))
                stats['failed'] += 1

        logger.info(f"Distribution list sync complete: {stats['synced']} synced, "
                   f"{stats['failed']} failed, {stats['skipped']} skipped")
        return stats

    def sync_distribution_list(self, dl_state: Dict[str, Any]) -> None:
        """
        Synchronize a single distribution list.

        Args:
            dl_state: Distribution list state dictionary from database

        Raises:
            MigrationException: If DL sync fails
        """
        dl_email = dl_state['dl_email']
        logger.info(f"Syncing distribution list: {dl_email}")

        try:
            # Get full details from Zimbra
            zimbra_details = self.source.get_distribution_list_details(dl_email)
            logger.debug(f"Retrieved Zimbra details for DL: {dl_email}")

            # Check if this is a dynamic DL (cannot migrate)
            if self.source.is_dynamic_distribution_list(zimbra_details):
                reason = "Dynamic distribution lists (LDAP-based) cannot be migrated"
                logger.warning(f"Skipping dynamic DL: {dl_email} - {reason}")
                self.state.mark_distribution_list_skipped(dl_email, reason)
                return

            # Get member list
            members = self.source.get_distribution_list_members(dl_email)

            if not members:
                logger.warning(f"Distribution list {dl_email} has no members")
                # Create it anyway as an empty alias that can be populated later
                members = []

            # Validate that member accounts exist in Mailcow
            validated_members = self._validate_members(members)

            if len(validated_members) < len(members):
                missing_count = len(members) - len(validated_members)
                logger.warning(f"DL {dl_email}: {missing_count} members don't exist in Mailcow yet")

            if not validated_members:
                reason = "No valid members exist in Mailcow yet"
                logger.warning(f"Skipping DL {dl_email}: {reason}")
                self.state.mark_distribution_list_skipped(dl_email, reason)
                return

            # Check if already exists in Mailcow
            if self.destination.alias_exists(dl_email):
                logger.info(f"Distribution list {dl_email} already exists in Mailcow as alias")
                mailcow_data = self.destination.get_alias(dl_email)
                self.state.mark_distribution_list_created(dl_email, mailcow_data)

                # Still process DL aliases
                self._sync_dl_aliases(dl_email, zimbra_details)
                return

            if self.dry_run:
                logger.info(f"[DRY RUN] Would create distribution list: {dl_email} "
                           f"with {len(validated_members)} members")
                return

            # Map Zimbra attributes to Mailcow format
            mailcow_attributes = self._map_dl_attributes(zimbra_details)

            # Create in Mailcow as a multi-recipient alias
            mailcow_data = self.destination.create_alias(
                alias=dl_email,
                target=validated_members,  # List of member emails
                attributes=mailcow_attributes
            )

            # Update state
            self.state.mark_distribution_list_created(dl_email, mailcow_data)
            logger.info(f"Successfully synced distribution list: {dl_email} "
                       f"with {len(validated_members)} members")

            # Sync any aliases that point to this DL
            self._sync_dl_aliases(dl_email, zimbra_details)

        except Exception as e:
            logger.error(f"Error syncing distribution list {dl_email}: {e}", exc_info=True)
            raise MigrationException(f"Failed to sync distribution list {dl_email}: {e}")

    def _validate_members(self, members: List[str]) -> List[str]:
        """
        Validate that member accounts exist in Mailcow.

        Args:
            members: List of member email addresses

        Returns:
            List of validated member emails that exist in Mailcow
        """
        validated = []

        for member in members:
            try:
                # Check if mailbox exists in Mailcow
                if self.destination.mailbox_exists(member):
                    validated.append(member)
                else:
                    logger.debug(f"Member {member} does not exist in Mailcow yet")
            except Exception as e:
                logger.warning(f"Error checking if member {member} exists: {e}")

        return validated

    def _sync_dl_aliases(self, dl_email: str, zimbra_details: Dict[str, Any]) -> None:
        """
        Synchronize aliases for a distribution list.

        Distribution lists can have their own aliases (alternate addresses).

        Args:
            dl_email: Distribution list email address
            zimbra_details: DL details from Zimbra
        """
        # Get aliases from zimbraMailAlias attribute
        aliases = zimbra_details.get('zimbraMailAlias', [])

        # Ensure it's a list
        if not isinstance(aliases, list):
            aliases = [aliases] if aliases else []

        if not aliases:
            logger.debug(f"No aliases found for distribution list {dl_email}")
            return

        logger.info(f"Found {len(aliases)} aliases for distribution list {dl_email}")

        for alias_address in aliases:
            try:
                self._sync_single_dl_alias(alias_address, dl_email, zimbra_details)
            except Exception as e:
                logger.error(f"Failed to sync DL alias {alias_address} -> {dl_email}: {e}")
                self.state.log_error('alias', alias_address, str(e))

    def _sync_single_dl_alias(self, alias_address: str, dl_email: str,
                              dl_zimbra_details: Dict[str, Any]) -> None:
        """
        Synchronize a single distribution list alias.

        Args:
            alias_address: Alias email address
            dl_email: Target distribution list email
            dl_zimbra_details: DL details from Zimbra
        """
        logger.debug(f"Syncing DL alias: {alias_address} -> {dl_email}")

        # Check if alias already exists
        if self.destination.alias_exists(alias_address):
            logger.info(f"DL alias {alias_address} already exists in Mailcow")
            return

        if self.dry_run:
            logger.info(f"[DRY RUN] Would create DL alias: {alias_address} -> {dl_email}")
            return

        # Get the same members as the parent DL
        members = self.source.get_distribution_list_members(dl_email)
        validated_members = self._validate_members(members)

        if not validated_members:
            logger.warning(f"Cannot create DL alias {alias_address}: no valid members")
            return

        # Create alias in Mailcow pointing to the same members
        try:
            mailcow_attributes = {'active': 1}
            self.destination.create_alias(
                alias=alias_address,
                target=validated_members,  # Same members as parent DL
                attributes=mailcow_attributes
            )

            logger.info(f"Successfully created DL alias: {alias_address} -> "
                       f"{len(validated_members)} members")

            # Track in state database
            alias_data = {
                'alias_email': alias_address,
                'target_email': dl_email,  # Reference to parent DL
                'domain_name': alias_address.split('@', 1)[1],
                'zimbra_data': {'type': 'dl_alias', 'parent_dl': dl_email}
            }
            self.state.upsert_alias(alias_data)
            self.state.mark_alias_created(alias_address, {})

        except Exception as e:
            logger.error(f"Failed to create DL alias {alias_address}: {e}")
            raise

    def _map_dl_attributes(self, zimbra_attrs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map Zimbra distribution list attributes to Mailcow format.

        Args:
            zimbra_attrs: Zimbra DL attributes

        Returns:
            Mailcow alias attributes
        """
        mailcow_attrs = {
            'active': 1  # Always active by default
        }

        # Check if DL is active in Zimbra
        if 'zimbraDistributionListStatus' in zimbra_attrs:
            status = zimbra_attrs['zimbraDistributionListStatus']
            mailcow_attrs['active'] = 1 if status == 'active' else 0
        elif 'zimbraMailStatus' in zimbra_attrs:
            status = zimbra_attrs['zimbraMailStatus']
            mailcow_attrs['active'] = 1 if status == 'enabled' else 0

        return mailcow_attrs
