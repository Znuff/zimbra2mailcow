"""
Zimbra source adapter for extracting domains, accounts, and data.

Uses SSH and Zimbra CLI tools (zmprov) to extract information.
"""

import logging
import re
from typing import List, Dict, Any, Optional

from .base import SourceAdapter
from ..utils.ssh import SSHClient
from ..utils.validators import validate_domain, validate_email_address
from ..exceptions import ZimbraError, ConnectionError, ValidationError

logger = logging.getLogger(__name__)


class ZimbraSource(SourceAdapter):
    """Zimbra source system adapter using SSH and zmprov."""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Zimbra source.

        Args:
            config: Zimbra configuration dictionary
        """
        self.config = config
        self.ssh_config = config['ssh']
        self.tools = config['tools']

        self.ssh_client = SSHClient(
            host=self.ssh_config['host'],
            port=self.ssh_config.get('port', 22),
            username=self.ssh_config.get('username', 'zimbra'),
            password=self.ssh_config.get('password'),
            key_file=self.ssh_config.get('key_file'),
            timeout=self.ssh_config.get('timeout', 30)
        )

        self.zmprov_path = self.tools.get('zmprov', '/opt/zimbra/bin/zmprov')

    def connect(self) -> None:
        """Establish SSH connection to Zimbra server."""
        try:
            self.ssh_client.connect()
            logger.info("Connected to Zimbra server")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Zimbra: {e}")

    def disconnect(self) -> None:
        """Close SSH connection."""
        self.ssh_client.disconnect()
        logger.info("Disconnected from Zimbra server")

    def test_connection(self) -> bool:
        """
        Test connection and zmprov availability.

        Returns:
            True if connection successful and zmprov works
        """
        try:
            self.connect()

            # Test zmprov command
            exit_code, stdout, stderr = self.ssh_client.execute(f"{self.zmprov_path} -h")

            if exit_code != 0:
                logger.error(f"zmprov not available or not working: {stderr}")
                return False

            logger.info("Zimbra connection test successful")
            return True

        except Exception as e:
            logger.error(f"Zimbra connection test failed: {e}")
            return False
        finally:
            self.disconnect()

    def get_all_domains(self) -> List[str]:
        """
        Get list of all domains from Zimbra.

        Returns:
            List of domain names

        Raises:
            ZimbraError: If command fails
        """
        command = f"{self.zmprov_path} -l gad"
        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get domains: {stderr}")

        # Parse output - each line is a domain
        domains = []
        for line in stdout.strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('#'):
                try:
                    validate_domain(line)
                    domains.append(line)
                except ValidationError as e:
                    logger.warning(f"Invalid domain in Zimbra output: {e}")

        logger.info(f"Found {len(domains)} domains in Zimbra")
        return domains

    def get_domain_details(self, domain: str) -> Dict[str, Any]:
        """
        Get detailed information about a domain.

        Args:
            domain: Domain name

        Returns:
            Dictionary with domain attributes

        Raises:
            ZimbraError: If command fails
        """
        command = f"{self.zmprov_path} -l gd {domain}"
        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get domain details for {domain}: {stderr}")

        # Parse zmprov output
        attributes = self._parse_zmprov_output(stdout)

        logger.debug(f"Retrieved details for domain: {domain}")
        return attributes

    def get_all_accounts(self, domain: Optional[str] = None) -> List[str]:
        """
        Get list of all accounts, optionally filtered by domain.

        Args:
            domain: Domain name to filter (optional)

        Returns:
            List of email addresses

        Raises:
            ZimbraError: If command fails
        """
        if domain:
            command = f"{self.zmprov_path} -l gaa {domain}"
        else:
            command = f"{self.zmprov_path} -l gaa"

        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get accounts: {stderr}")

        # Parse output - each line is an email address
        accounts = []
        for line in stdout.strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('#'):
                try:
                    email = validate_email_address(line)
                    accounts.append(email)
                except ValidationError as e:
                    logger.warning(f"Invalid email in Zimbra output: {e}")

        filter_desc = f" in domain {domain}" if domain else ""
        logger.info(f"Found {len(accounts)} accounts{filter_desc}")
        return accounts

    def get_account_details(self, email: str) -> Dict[str, Any]:
        """
        Get detailed information about an account.

        Args:
            email: Email address

        Returns:
            Dictionary with account attributes including aliases

        Raises:
            ZimbraError: If command fails
        """
        command = f"{self.zmprov_path} -l ga {email}"
        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get account details for {email}: {stderr}")

        # Parse zmprov output
        attributes = self._parse_zmprov_output(stdout)

        logger.debug(f"Retrieved details for account: {email}")
        return attributes

    def get_account_password(self, email: str, account_details: Optional[Dict[str, Any]] = None) -> Dict[str, Optional[str]]:
        """
        Get account password hash and scheme.

        Args:
            email: Email address
            account_details: Optional pre-fetched account details to extract password from.
                           If not provided, will fetch account details.

        Returns:
            Dictionary with 'hash' and 'scheme' keys (values may be None if no password found)

        Raises:
            ZimbraError: If command fails
        """
        # If account_details provided, extract password from it
        if account_details is not None:
            attributes = account_details
        else:
            # Fetch account details if not provided
            command = f"{self.zmprov_path} -l ga {email} userPassword"
            exit_code, stdout, stderr = self._execute_command(command)

            if exit_code != 0:
                raise ZimbraError(f"Failed to get password for {email}: {stderr}")

            # Parse password output
            attributes = self._parse_zmprov_output(stdout)

        # Extract password from attributes
        password_hash = attributes.get('userPassword', [''])[0] if isinstance(attributes.get('userPassword'), list) else attributes.get('userPassword', '')

        if not password_hash:
            logger.warning(f"No password hash found for {email}")
            return {'hash': None, 'scheme': None}

        # Extract scheme from hash (e.g., {SSHA}base64data)
        scheme_match = re.match(r'\{([^}]+)\}', password_hash)
        scheme = scheme_match.group(1) if scheme_match else 'UNKNOWN'

        logger.debug(f"Retrieved password hash for {email} (scheme: {scheme})")
        return {
            'hash': password_hash,
            'scheme': scheme
        }

    # Distribution List Operations

    def get_all_distribution_lists(self, domain: Optional[str] = None) -> List[str]:
        """
        Get list of all distribution lists from Zimbra.

        Args:
            domain: Domain name to filter (optional)

        Returns:
            List of distribution list email addresses

        Raises:
            ZimbraError: If command fails
        """
        if domain:
            command = f"{self.zmprov_path} -l gadl {domain}"
        else:
            command = f"{self.zmprov_path} -l gadl"

        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get distribution lists: {stderr}")

        # Parse output - each line is a DL email address
        distribution_lists = []
        for line in stdout.strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('#'):
                try:
                    email = validate_email_address(line)
                    distribution_lists.append(email)
                except ValidationError as e:
                    logger.warning(f"Invalid DL email in Zimbra output: {e}")

        filter_desc = f" in domain {domain}" if domain else ""
        logger.info(f"Found {len(distribution_lists)} distribution lists{filter_desc}")
        return distribution_lists

    def get_distribution_list_details(self, dl_address: str) -> Dict[str, Any]:
        """
        Get detailed information about a distribution list.

        Args:
            dl_address: Distribution list email address

        Returns:
            Dictionary with DL attributes including members

        Raises:
            ZimbraError: If command fails
        """
        command = f"{self.zmprov_path} gdl {dl_address}"
        exit_code, stdout, stderr = self._execute_command(command)

        if exit_code != 0:
            raise ZimbraError(f"Failed to get distribution list details for {dl_address}: {stderr}")

        # Parse zmprov output
        attributes = self._parse_zmprov_output(stdout)

        logger.debug(f"Retrieved details for distribution list: {dl_address}")
        return attributes

    def get_distribution_list_members(self, dl_address: str) -> List[str]:
        """
        Get member list for a distribution list.

        Args:
            dl_address: Distribution list email address

        Returns:
            List of member email addresses

        Raises:
            ZimbraError: If command fails
        """
        # Get full details and extract members
        dl_details = self.get_distribution_list_details(dl_address)

        # Members are stored in zimbraMailForwardingAddress
        members = dl_details.get('zimbraMailForwardingAddress', [])

        # Ensure it's a list
        if not isinstance(members, list):
            members = [members] if members else []

        logger.debug(f"Found {len(members)} members in distribution list {dl_address}")
        return members

    def is_dynamic_distribution_list(self, dl_details: Dict[str, Any]) -> bool:
        """
        Check if a distribution list is dynamic (uses LDAP query).

        Dynamic distribution lists use LDAP queries to automatically populate
        members and cannot be migrated directly to Mailcow.

        Args:
            dl_details: Distribution list details dictionary

        Returns:
            True if the DL is dynamic (has memberURL attribute)
        """
        return 'memberURL' in dl_details and dl_details['memberURL'] is not None

    def _execute_command(self, command: str) -> tuple:
        """
        Execute a command via SSH.

        Args:
            command: Command to execute

        Returns:
            Tuple of (exit_code, stdout, stderr)

        Raises:
            ConnectionError: If not connected
        """
        if not self.ssh_client.client:
            raise ConnectionError("Not connected to Zimbra server")

        return self.ssh_client.execute(command)

    def _parse_zmprov_output(self, output: str) -> Dict[str, Any]:
        """
        Parse zmprov command output into a dictionary.

        zmprov output format:
        # domain example.com
        key1: value1
        key2: value2
        key3: value3_part1
          value3_part2
        key4: value4

        Multi-value attributes are returned as lists.

        Args:
            output: zmprov command output

        Returns:
            Dictionary of attributes
        """
        attributes = {}
        current_key = None
        current_value = []

        for line in output.split('\n'):
            # Skip comments and empty lines
            if line.startswith('#') or not line.strip():
                continue

            # Check if this is a key-value line (starts at column 0)
            if line and not line[0].isspace():
                # Save previous key-value if exists
                if current_key:
                    self._add_attribute(attributes, current_key, current_value)

                # Parse new key-value
                if ':' in line:
                    key, value = line.split(':', 1)
                    current_key = key.strip()
                    current_value = [value.strip()] if value.strip() else []
                else:
                    # Malformed line, skip
                    current_key = None
                    current_value = []

            # Continuation line (starts with whitespace)
            elif line and line[0].isspace() and current_key:
                current_value.append(line.strip())

        # Save last key-value
        if current_key:
            self._add_attribute(attributes, current_key, current_value)

        return attributes

    def _add_attribute(self, attributes: Dict, key: str, values: List[str]) -> None:
        """
        Add an attribute to the attributes dictionary.

        Args:
            attributes: Attributes dictionary
            key: Attribute key
            values: List of values
        """
        if not values:
            attributes[key] = None
        elif len(values) == 1:
            attributes[key] = values[0]
        else:
            # Multiple values - store as list
            attributes[key] = values

        # Special handling for multi-value attributes that should always be lists
        multi_value_attrs = ['zimbraMailAlias', 'zimbraDomainName']
        if key in multi_value_attrs and not isinstance(attributes[key], list):
            attributes[key] = [attributes[key]] if attributes[key] else []

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
