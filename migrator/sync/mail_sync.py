"""
Mail synchronization logic using imapsync.

Handles syncing mail from Zimbra IMAP to Mailcow IMAP using imapsync.
"""

import logging
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from ..db.state_manager import StateManager
from ..exceptions import SyncError

logger = logging.getLogger(__name__)


class MailSync:
    """Handles mail synchronization using imapsync."""

    def __init__(self, config: Dict[str, Any], state_manager: StateManager, dry_run: bool = False,
                 source: Optional[Any] = None, destination: Optional[Any] = None):
        """
        Initialize MailSync.

        Args:
            config: Configuration dictionary
            state_manager: State manager for tracking progress
            dry_run: If True, don't make actual changes
            source: Optional source adapter (for compatibility)
            destination: Optional destination adapter (for compatibility)
        """
        self.config = config
        self.state = state_manager
        self.dry_run = dry_run

        # Extract configuration
        self.zimbra_imap_host = config['zimbra']['imap']['host']
        self.zimbra_imap_port = config['zimbra']['imap'].get('port', 993)
        self.zimbra_use_ssl = config['zimbra']['imap'].get('ssl', True)

        self.mailcow_imap_host = config['mailcow']['imap']['host']
        self.mailcow_imap_port = config['mailcow']['imap'].get('port', 993)
        self.mailcow_use_ssl = config['mailcow']['imap'].get('ssl', True)

        self.max_workers = config['migration']['concurrent'].get('mail_sync', 3)
        self.imapsync_options = config['migration']['mail_sync'].get('imapsync_options', [])
        self.timeout = 3600  # 1 hour timeout for imapsync
        self.max_messages_threshold = config['migration']['mail_sync'].get('max_messages_threshold', 100000)

    def sync_all(self, resync_hours: int = 24, filters: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
        """
        Synchronize mail for all accounts needing sync.

        Args:
            resync_hours: Hours since last sync to trigger resync
            filters: Optional filters to apply
                - include_accounts: List of email addresses to sync
                - include_domains: List of domains to sync
                - exclude_accounts: List of email addresses to skip
                - exclude_domains: List of domains to skip
                - max_messages_threshold: Override threshold for skipping large mailboxes

        Returns:
            Dictionary with statistics (synced, failed, skipped)
        """
        # Get all accounts needing sync
        accounts = self.state.get_accounts_needing_mail_sync(resync_hours)
        logger.info(f"Found {len(accounts)} accounts needing mail sync")

        # Apply filters if provided
        if filters:
            accounts = self._apply_filters(accounts, filters)
            logger.info(f"After filtering: {len(accounts)} accounts to sync")

        if not accounts:
            logger.info("No accounts need mail synchronization")
            return {'synced': 0, 'failed': 0, 'skipped': 0}

        stats = {'synced': 0, 'failed': 0, 'skipped': 0}

        # Use ThreadPoolExecutor for concurrent syncing
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all sync jobs
            future_to_account = {
                executor.submit(self.sync_mail, account): account
                for account in accounts
            }

            # Process completed futures
            for future in as_completed(future_to_account):
                account = future_to_account[future]
                email = account['email']

                try:
                    result = future.result()
                    if result['success']:
                        stats['synced'] += 1
                        logger.info(f"Successfully synced mail for {email}")
                    else:
                        stats['failed'] += 1
                        logger.error(f"Failed to sync mail for {email}: {result.get('error')}")
                except Exception as e:
                    stats['failed'] += 1
                    logger.error(f"Exception syncing mail for {email}: {e}", exc_info=True)

        logger.info(f"Mail sync complete: {stats['synced']} synced, {stats['failed']} failed, {stats['skipped']} skipped")
        return stats

    def sync_mail(self, account_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synchronize mail for a single account.

        Args:
            account_state: Account state dictionary from database

        Returns:
            Dictionary with sync results (success, error, stats)
        """
        email = account_state['email']
        account_id = account_state['id']
        logger.info(f"Starting mail sync for: {email}")

        # Create sync job in database
        job_id = self.state.create_sync_job(email, account_id)

        # Update job status to running
        self.state.update_sync_job(job_id, 'running')

        try:
            # Get password from account state (Zimbra password)
            # In a real scenario, you'd extract this from zimbra_data or password_hash
            zimbra_password = self._extract_password(account_state, 'zimbra')
            mailcow_password = self._extract_password(account_state, 'mailcow')

            if not zimbra_password:
                raise SyncError(f"No Zimbra password available for {email}")

            if not mailcow_password:
                raise SyncError(f"No Mailcow password available for {email}")

            # Build imapsync command
            command = self._build_imapsync_command(
                email=email,
                zimbra_password=zimbra_password,
                mailcow_password=mailcow_password
            )

            if self.dry_run:
                logger.info(f"[DRY RUN] Would execute imapsync for: {email}")
                # Sanitize command for logging
                sanitized_cmd = self._sanitize_command(command)
                self.state.update_sync_job(
                    job_id,
                    'completed',
                    stats={'messages_transferred': 0, 'bytes_transferred': 0},
                    command=' '.join(sanitized_cmd)
                )
                return {'success': True, 'dry_run': True}

            # Execute imapsync
            start_time = datetime.now()
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout
            )
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            # Parse output for statistics
            stats = self._parse_imapsync_output(result.stdout + result.stderr)
            stats['duration_seconds'] = duration

            # Sanitize command for logging
            sanitized_cmd = self._sanitize_command(command)

            # Check exit code
            if result.returncode == 0:
                # Success
                logger.info(f"Mail sync successful for {email}: {stats.get('messages_transferred', 0)} messages, {stats.get('bytes_transferred', 0)} bytes")

                # Update sync job
                self.state.update_sync_job(
                    job_id,
                    'completed',
                    stats=stats,
                    command=' '.join(sanitized_cmd),
                    exit_code=result.returncode,
                    output=result.stdout[:10000]  # Limit output size
                )

                # Mark account as synced
                self.state.mark_account_synced(email)

                return {'success': True, 'stats': stats}
            else:
                # Failed
                error_msg = f"imapsync exited with code {result.returncode}"
                logger.error(f"Mail sync failed for {email}: {error_msg}")

                stats['error'] = error_msg

                # Update sync job
                self.state.update_sync_job(
                    job_id,
                    'failed',
                    stats=stats,
                    command=' '.join(sanitized_cmd),
                    exit_code=result.returncode,
                    output=(result.stdout + result.stderr)[:10000]  # Limit output size
                )

                return {'success': False, 'error': error_msg, 'stats': stats}

        except subprocess.TimeoutExpired:
            error_msg = f"imapsync timeout after {self.timeout} seconds"
            logger.error(f"Mail sync timeout for {email}")

            self.state.update_sync_job(
                job_id,
                'failed',
                stats={'error': error_msg}
            )

            return {'success': False, 'error': error_msg}

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Mail sync exception for {email}: {error_msg}", exc_info=True)

            self.state.update_sync_job(
                job_id,
                'failed',
                stats={'error': error_msg}
            )

            # Log error
            self.state.log_error(
                'sync_job',
                email,
                error_msg,
                entity_id=job_id,
                error_type='sync_error'
            )

            return {'success': False, 'error': error_msg}

    def _apply_filters(self, accounts: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Apply filters to account list.

        Args:
            accounts: List of account dictionaries
            filters: Filter criteria

        Returns:
            Filtered list of accounts
        """
        filtered = accounts

        # Include specific accounts
        if 'include_accounts' in filters and filters['include_accounts']:
            include_set = set(filters['include_accounts'])
            filtered = [a for a in filtered if a['email'] in include_set]
            logger.info(f"Filtered to {len(filtered)} accounts by include_accounts")

        # Include specific domains
        if 'include_domains' in filters and filters['include_domains']:
            include_domains = set(filters['include_domains'])
            filtered = [a for a in filtered if a.get('domain_name') in include_domains]
            logger.info(f"Filtered to {len(filtered)} accounts by include_domains")

        # Exclude specific accounts
        if 'exclude_accounts' in filters and filters['exclude_accounts']:
            exclude_set = set(filters['exclude_accounts'])
            filtered = [a for a in filtered if a['email'] not in exclude_set]
            logger.info(f"Filtered to {len(filtered)} accounts by exclude_accounts")

        # Exclude specific domains
        if 'exclude_domains' in filters and filters['exclude_domains']:
            exclude_domains = set(filters['exclude_domains'])
            filtered = [a for a in filtered if a.get('domain_name') not in exclude_domains]
            logger.info(f"Filtered to {len(filtered)} accounts by exclude_domains")

        # Apply message threshold filter
        threshold = filters.get('max_messages_threshold', self.max_messages_threshold)
        if threshold and threshold > 0:
            original_count = len(filtered)
            # Filter out accounts with too many messages
            # Note: This requires message count to be stored in zimbra_data
            filtered_with_threshold = []
            for account in filtered:
                message_count = self._get_message_count(account)
                if message_count is None or message_count <= threshold:
                    filtered_with_threshold.append(account)
                else:
                    logger.info(f"Skipping {account['email']}: {message_count} messages exceeds threshold {threshold}")

            if len(filtered_with_threshold) < original_count:
                logger.info(f"Filtered out {original_count - len(filtered_with_threshold)} accounts exceeding message threshold")
            filtered = filtered_with_threshold

        return filtered

    def _get_message_count(self, account: Dict[str, Any]) -> Optional[int]:
        """
        Get message count for an account from stored data.

        Args:
            account: Account dictionary

        Returns:
            Message count or None if not available
        """
        import json

        # Try to get from zimbra_data
        zimbra_data = account.get('zimbra_data')
        if zimbra_data:
            try:
                data = json.loads(zimbra_data) if isinstance(zimbra_data, str) else zimbra_data
                # Common Zimbra attributes for message count
                if 'zimbraMailQuota' in data:
                    # This is quota, not message count, but we can estimate
                    pass
                # For now, return None - would need to query IMAP or store during discovery
            except (json.JSONDecodeError, TypeError):
                pass

        return None

    def _build_imapsync_command(self, email: str, zimbra_password: str,
                                 mailcow_password: str) -> List[str]:
        """
        Build imapsync command with all options.

        Args:
            email: Email address
            zimbra_password: Zimbra IMAP password
            mailcow_password: Mailcow IMAP password

        Returns:
            Command as list of strings
        """
        command = [
            'imapsync',
            '--host1', self.zimbra_imap_host,
            '--port1', str(self.zimbra_imap_port),
            '--user1', email,
            '--password1', zimbra_password,
            '--host2', self.mailcow_imap_host,
            '--port2', str(self.mailcow_imap_port),
            '--user2', email,
            '--password2', mailcow_password,
        ]

        # Add SSL options
        if self.zimbra_use_ssl:
            command.append('--ssl1')

        if self.mailcow_use_ssl:
            command.append('--ssl2')

        # Add additional options from config
        command.extend(self.imapsync_options)

        return command

    def _parse_imapsync_output(self, output: str) -> Dict[str, Any]:
        """
        Parse imapsync output to extract statistics.

        Args:
            output: Combined stdout and stderr from imapsync

        Returns:
            Dictionary with parsed statistics
        """
        stats = {
            'messages_transferred': 0,
            'messages_skipped': 0,
            'bytes_transferred': 0
        }

        # Parse messages transferred
        # Example: "Messages transferred: 123"
        match = re.search(r'Messages\s+transferred[:\s]+(\d+)', output, re.IGNORECASE)
        if match:
            stats['messages_transferred'] = int(match.group(1))

        # Parse messages skipped
        # Example: "Messages skipped: 45"
        match = re.search(r'Messages\s+skipped[:\s]+(\d+)', output, re.IGNORECASE)
        if match:
            stats['messages_skipped'] = int(match.group(1))

        # Parse total bytes
        # Example: "Total bytes transferred: 1234567890"
        match = re.search(r'Total\s+bytes[:\s]+(\d+)', output, re.IGNORECASE)
        if match:
            stats['bytes_transferred'] = int(match.group(1))

        # Alternative patterns for bytes
        if stats['bytes_transferred'] == 0:
            match = re.search(r'Bytes\s+transferred[:\s]+(\d+)', output, re.IGNORECASE)
            if match:
                stats['bytes_transferred'] = int(match.group(1))

        return stats

    def _extract_password(self, account_state: Dict[str, Any], system: str) -> Optional[str]:
        """
        Extract password for account from state.

        Args:
            account_state: Account state dictionary
            system: 'zimbra' or 'mailcow'

        Returns:
            Password string or None
        """
        # In a real implementation, this would:
        # 1. For Zimbra: use the user's actual password (if migrated) or admin delegation
        # 2. For Mailcow: use the newly set password from account creation

        # For now, we'll try to extract from mailcow_data or use fallback
        if system == 'mailcow':
            # Try to get password from mailcow_data
            import json
            mailcow_data = account_state.get('mailcow_data')
            if mailcow_data:
                try:
                    data = json.loads(mailcow_data) if isinstance(mailcow_data, str) else mailcow_data
                    if 'password' in data:
                        return data['password']
                except (json.JSONDecodeError, TypeError):
                    pass

            # Use fallback password from config
            return self.config['migration']['passwords'].get('fallback_password')

        elif system == 'zimbra':
            # For Zimbra, we need the original password
            # This would typically be extracted during account discovery
            import json
            zimbra_data = account_state.get('zimbra_data')
            if zimbra_data:
                try:
                    data = json.loads(zimbra_data) if isinstance(zimbra_data, str) else zimbra_data
                    if 'password' in data:
                        return data['password']
                except (json.JSONDecodeError, TypeError):
                    pass

            # Use fallback password from config
            return self.config['migration']['passwords'].get('fallback_password')

        return None

    def _sanitize_command(self, command: List[str]) -> List[str]:
        """
        Sanitize command by replacing passwords with asterisks.

        Args:
            command: Command as list of strings

        Returns:
            Sanitized command
        """
        sanitized = []
        hide_next = False

        for arg in command:
            if hide_next:
                sanitized.append('********')
                hide_next = False
            elif arg in ['--password1', '--password2']:
                sanitized.append(arg)
                hide_next = True
            else:
                sanitized.append(arg)

        return sanitized
