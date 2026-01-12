"""
Account synchronization logic.

Handles migrating accounts from Zimbra to Mailcow, including password hashes
and associated aliases.
"""

import logging
from typing import Dict, Any, List, Optional

from ..sources.base import SourceAdapter
from ..destinations.base import DestinationAdapter
from ..db.state_manager import StateManager
from ..exceptions import MigrationException, ZimbraError, MailcowError
from ..utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)


class AccountSync:
    """Handles account migration logic."""

    def __init__(self, source: SourceAdapter, destination: DestinationAdapter,
                 state_manager: StateManager, dry_run: bool = False):
        """
        Initialize AccountSync.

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
        Synchronize all pending accounts.

        Args:
            filters: Optional filters
                - exclude_accounts: List of email addresses to skip
                - exclude_domains: List of domains to skip
                - include_accounts: List of email addresses to sync (if specified, only these)
                - include_domains: List of domains to sync (if specified, only these)

        Returns:
            Dictionary with statistics (synced, failed, skipped)
        """
        if filters is None:
            filters = {}

        exclude_accounts = filters.get('exclude_accounts', [])
        exclude_domains = filters.get('exclude_domains', [])
        include_accounts = filters.get('include_accounts', [])
        include_domains = filters.get('include_domains', [])

        pending_accounts = self.state.get_pending_accounts()
        logger.info(f"Found {len(pending_accounts)} accounts to sync")

        stats = {'synced': 0, 'failed': 0, 'skipped': 0}

        for account_state in pending_accounts:
            email = account_state['email']
            domain = account_state['domain_name']

            # Check if account is in include list (if specified)
            if include_accounts and email not in include_accounts:
                logger.debug(f"Skipping {email}: not in include_accounts list")
                stats['skipped'] += 1
                continue

            # Check if domain is in include list (if specified)
            if include_domains and domain not in include_domains:
                logger.debug(f"Skipping {email}: domain {domain} not in include_domains list")
                stats['skipped'] += 1
                continue

            # Check if account is excluded
            if email in exclude_accounts:
                logger.info(f"Skipping excluded account: {email}")
                stats['skipped'] += 1
                continue

            # Check if domain is excluded
            if domain in exclude_domains:
                logger.info(f"Skipping account {email} (domain {domain} is excluded)")
                stats['skipped'] += 1
                continue

            try:
                self.sync_account(account_state)
                stats['synced'] += 1
            except Exception as e:
                logger.error(f"Failed to sync account {email}: {e}")
                self.state.mark_account_failed(email, str(e))
                self.state.log_error('account', email, str(e))
                stats['failed'] += 1

        logger.info(f"Account sync complete: {stats['synced']} synced, "
                   f"{stats['failed']} failed, {stats['skipped']} skipped")
        return stats

    def sync_account(self, account_state: Dict[str, Any]) -> None:
        """
        Synchronize a single account.

        Args:
            account_state: Account state dictionary from database

        Raises:
            MigrationException: If account sync fails
        """
        email = account_state['email']
        logger.info(f"Syncing account: {email}")

        try:
            # Get full details from Zimbra including aliases
            zimbra_details = self.source.get_account_details(email)
            logger.debug(f"Retrieved Zimbra details for account: {email}")

            # Get password hash from Zimbra
            password_data = self._get_password_with_fallback(email)

            # Check if already exists in Mailcow
            if self.destination.mailbox_exists(email):
                logger.info(f"Mailbox {email} already exists in Mailcow")
                mailcow_data = self.destination.get_mailbox(email)
                self.state.mark_account_created(email, mailcow_data)

                # Still sync aliases for existing account
                self._sync_account_aliases(email, zimbra_details)
                return

            if self.dry_run:
                logger.info(f"[DRY RUN] Would create account: {email}")
                logger.info(f"[DRY RUN] Password scheme: {password_data.get('scheme', 'N/A')}")

                # Log aliases that would be created
                aliases = zimbra_details.get('zimbraMailAlias', [])
                if aliases:
                    logger.info(f"[DRY RUN] Would create {len(aliases)} aliases for {email}")
                    for alias in aliases:
                        logger.info(f"[DRY RUN]   - {alias}")
                return

            # Map Zimbra attributes to Mailcow format
            mailcow_attributes = self._map_account_attributes(zimbra_details, password_data)

            # Create mailbox in Mailcow
            mailcow_data = self._create_mailbox_with_retry(email, mailcow_attributes)

            # Update state
            self.state.mark_account_created(email, mailcow_data)
            logger.info(f"Successfully synced account: {email}")

            # Sync aliases after successful account creation
            self._sync_account_aliases(email, zimbra_details)

            # Check for and log mail forwarding rules
            self._check_mail_forwarding(email, zimbra_details)

        except Exception as e:
            logger.error(f"Error syncing account {email}: {e}", exc_info=True)
            raise MigrationException(f"Failed to sync account {email}: {e}")

    def _get_password_with_fallback(self, email: str) -> Dict[str, Any]:
        """
        Get account password with fallback support.

        Args:
            email: Email address

        Returns:
            Dictionary with password hash and scheme, or fallback password
        """
        try:
            password_data = self.source.get_account_password(email)

            if password_data.get('hash'):
                logger.debug(f"Retrieved password hash for {email} (scheme: {password_data.get('scheme')})")
                return password_data
            else:
                logger.warning(f"No password hash available for {email}, will use fallback")
                return self._generate_fallback_password(email)

        except ZimbraError as e:
            logger.warning(f"Failed to get password for {email}: {e}. Using fallback.")
            return self._generate_fallback_password(email)

    def _generate_fallback_password(self, email: str) -> Dict[str, Any]:
        """
        Generate a fallback password for accounts without retrievable passwords.

        Args:
            email: Email address

        Returns:
            Dictionary with fallback password
        """
        import secrets
        import string

        # Generate a secure random password
        alphabet = string.ascii_letters + string.digits + string.punctuation
        fallback_password = ''.join(secrets.choice(alphabet) for _ in range(16))

        logger.info(f"Generated fallback password for {email} (user must reset)")

        return {
            'hash': None,
            'scheme': None,
            'fallback_password': fallback_password,
            'force_pw_update': True
        }

    @retry_with_backoff(max_attempts=3, exceptions=(MailcowError,))
    def _create_mailbox_with_retry(self, email: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create mailbox with retry logic.

        Args:
            email: Email address
            attributes: Mailbox attributes

        Returns:
            Mailcow response data

        Raises:
            MailcowError: If creation fails after retries
        """
        return self.destination.create_mailbox(email, attributes)

    def _map_account_attributes(self, zimbra_attrs: Dict[str, Any],
                                password_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map Zimbra account attributes to Mailcow format.

        Args:
            zimbra_attrs: Zimbra account attributes
            password_data: Password hash and scheme data

        Returns:
            Mailcow mailbox attributes
        """
        mailcow_attrs = {
            'active': 1,
            'quota': 5120,  # 5GB default
        }

        # Map display name
        if 'displayName' in zimbra_attrs:
            mailcow_attrs['name'] = zimbra_attrs['displayName']
        elif 'cn' in zimbra_attrs:
            mailcow_attrs['name'] = zimbra_attrs['cn']

        # Map quota (convert from bytes to MB)
        if 'zimbraMailQuota' in zimbra_attrs:
            try:
                quota_bytes = int(zimbra_attrs['zimbraMailQuota'])
                if quota_bytes > 0:
                    quota_mb = quota_bytes // (1024 * 1024)
                    mailcow_attrs['quota'] = quota_mb
                else:
                    # 0 means unlimited in Zimbra, use large quota
                    mailcow_attrs['quota'] = 102400  # 100GB
            except (ValueError, TypeError) as e:
                logger.warning(f"Failed to parse zimbraMailQuota: {e}")

        # Map account status
        if 'zimbraAccountStatus' in zimbra_attrs:
            status = zimbra_attrs['zimbraAccountStatus']
            mailcow_attrs['active'] = 1 if status == 'active' else 0

        # Handle password - prefer hash over fallback
        if password_data.get('hash'):
            # Use password hash if available
            mailcow_attrs['password_hash'] = password_data['hash']
            logger.debug(f"Using password hash with scheme: {password_data.get('scheme')}")
        elif password_data.get('fallback_password'):
            # Use fallback password
            mailcow_attrs['password'] = password_data['fallback_password']
            if password_data.get('force_pw_update'):
                mailcow_attrs['force_pw_update'] = 1
            logger.debug("Using fallback password (force update enabled)")
        else:
            # Last resort: generate a random password
            logger.warning("No password available, generating random password")
            fallback = self._generate_fallback_password("unknown")
            mailcow_attrs['password'] = fallback['fallback_password']
            mailcow_attrs['force_pw_update'] = 1

        return mailcow_attrs

    def _sync_account_aliases(self, email: str, zimbra_details: Dict[str, Any]) -> None:
        """
        Synchronize aliases for an account.

        Args:
            email: Target email address
            zimbra_details: Zimbra account details containing zimbraMailAlias
        """
        # Extract aliases from Zimbra account details
        aliases = zimbra_details.get('zimbraMailAlias', [])

        # Ensure aliases is a list
        if not isinstance(aliases, list):
            aliases = [aliases] if aliases else []

        if not aliases:
            logger.debug(f"No aliases found for account {email}")
            return

        logger.info(f"Found {len(aliases)} aliases for account {email}")

        # Track alias sync statistics
        alias_stats = {'created': 0, 'exists': 0, 'failed': 0}

        for alias_address in aliases:
            if not alias_address or alias_address == email:
                # Skip empty or self-referential aliases
                continue

            try:
                self._sync_single_alias(alias_address, email)
                alias_stats['created'] += 1
            except Exception as e:
                logger.error(f"Failed to sync alias {alias_address} -> {email}: {e}")
                alias_stats['failed'] += 1

                # Store alias in state for later retry
                try:
                    # Extract domain from alias
                    alias_domain = alias_address.split('@')[1] if '@' in alias_address else ''

                    self.state.upsert_alias({
                        'alias_email': alias_address,
                        'target_email': email,
                        'domain_name': alias_domain,
                        'status': 'failed',
                        'zimbra_data': {'source': 'zimbraMailAlias'}
                    })

                    # Log the error
                    self.state.log_error('alias', alias_address, str(e))
                except Exception as state_error:
                    logger.error(f"Failed to update alias state: {state_error}")

        logger.info(f"Alias sync for {email}: {alias_stats['created']} created, "
                   f"{alias_stats['exists']} already exist, {alias_stats['failed']} failed")

    def _sync_single_alias(self, alias_address: str, target_email: str) -> None:
        """
        Synchronize a single alias.

        Args:
            alias_address: Alias email address
            target_email: Target email address

        Raises:
            MailcowError: If alias creation fails
        """
        # Extract domain from alias
        if '@' not in alias_address:
            logger.warning(f"Invalid alias address (no domain): {alias_address}")
            return

        alias_domain = alias_address.split('@')[1]

        # Update state database
        self.state.upsert_alias({
            'alias_email': alias_address,
            'target_email': target_email,
            'domain_name': alias_domain,
            'status': 'pending',
            'zimbra_data': {'source': 'zimbraMailAlias'}
        })

        # Check if alias already exists in Mailcow
        if self.destination.alias_exists(alias_address):
            logger.info(f"Alias {alias_address} already exists in Mailcow")

            # Get existing alias data and update state
            try:
                mailcow_data = self.destination.get_alias(alias_address)
                self.state.mark_alias_created(alias_address, mailcow_data)
            except Exception as e:
                logger.warning(f"Could not get existing alias data: {e}")
                self.state.mark_alias_created(alias_address, None)
            return

        if self.dry_run:
            logger.info(f"[DRY RUN] Would create alias: {alias_address} -> {target_email}")
            return

        # Create alias in Mailcow
        try:
            mailcow_data = self._create_alias_with_retry(alias_address, target_email)

            # Update state
            self.state.mark_alias_created(alias_address, mailcow_data)
            logger.info(f"Successfully created alias: {alias_address} -> {target_email}")

        except Exception as e:
            # Mark as failed in state
            self.state.mark_alias_failed(alias_address, str(e))
            raise

    @retry_with_backoff(max_attempts=3, exceptions=(MailcowError,))
    def _create_alias_with_retry(self, alias: str, target: str) -> Dict[str, Any]:
        """
        Create alias with retry logic.

        Args:
            alias: Alias email address
            target: Target email address

        Returns:
            Mailcow response data

        Raises:
            MailcowError: If creation fails after retries
        """
        return self.destination.create_alias(alias, target, {'active': 1})

    def _check_mail_forwarding(self, email: str, zimbra_details: Dict[str, Any]) -> None:
        """
        Check for and log mail forwarding rules from Zimbra.

        Mail forwarding (zimbraMailForwardingAddress) cannot be automatically migrated
        because Mailcow handles forwarding differently. This method detects forwarding
        rules and logs them for manual setup after migration.

        Args:
            email: Account email address
            zimbra_details: Zimbra account details
        """
        # Extract forwarding addresses from Zimbra account details
        forwarding_addresses = zimbra_details.get('zimbraMailForwardingAddress', [])

        # Ensure it's a list
        if not isinstance(forwarding_addresses, list):
            forwarding_addresses = [forwarding_addresses] if forwarding_addresses else []

        # Filter out empty values and the account's own address
        forwarding_addresses = [addr for addr in forwarding_addresses if addr and addr != email]

        if not forwarding_addresses:
            return

        # Log warning about manual forwarding setup required
        logger.warning(f"Account {email} has {len(forwarding_addresses)} forwarding rule(s) "
                      f"that require manual setup in Mailcow:")
        for forward_addr in forwarding_addresses:
            logger.warning(f"  {email} -> {forward_addr}")

        # Check if there's also a zimbraPrefMailForwardingAddress (user preference)
        user_forward_pref = zimbra_details.get('zimbraPrefMailForwardingAddress', '')
        if user_forward_pref and user_forward_pref != email:
            logger.info(f"  User forwarding preference: {user_forward_pref}")

        # Check if local delivery is disabled (important for forwarding-only accounts)
        local_delivery = zimbra_details.get('zimbraPrefMailLocalDeliveryDisabled', 'FALSE')
        if local_delivery.upper() == 'TRUE':
            logger.warning(f"  Note: {email} has local delivery DISABLED (forwarding-only account)")
        else:
            logger.info(f"  Note: {email} has local delivery enabled (copy forwarding)")

        # Store forwarding information in account state for reporting
        try:
            account_data = self.state.get_account(email)
            if account_data:
                # Update zimbra_data to include forwarding info
                import json
                zimbra_data = json.loads(account_data.get('zimbra_data', '{}')) if account_data.get('zimbra_data') else {}
                zimbra_data['mail_forwarding'] = {
                    'addresses': forwarding_addresses,
                    'local_delivery_disabled': local_delivery.upper() == 'TRUE',
                    'user_preference': user_forward_pref if user_forward_pref else None
                }

                # Update the account record
                self.state.conn.execute("""
                    UPDATE accounts
                    SET zimbra_data = ?
                    WHERE email = ?
                """, (json.dumps(zimbra_data), email))
                self.state.conn.commit()

                logger.debug(f"Stored forwarding info for {email} in database")
        except Exception as e:
            logger.error(f"Failed to store forwarding info for {email}: {e}")

        # Log to error_log for reporting purposes
        forwarding_summary = f"Forwarding: {', '.join(forwarding_addresses)}"
        if local_delivery.upper() == 'TRUE':
            forwarding_summary += " (forwarding-only, no local copy)"
        else:
            forwarding_summary += " (copy forwarding, local delivery enabled)"

        self.state.log_error('forwarding_required', email, forwarding_summary)
