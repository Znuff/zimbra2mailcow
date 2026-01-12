"""
Mailcow destination adapter for creating domains, mailboxes, and aliases.

Uses Mailcow REST API to create resources.
"""

import logging
import requests
from typing import Dict, Any, List, Optional, Union
from urllib.parse import urljoin

from .base import DestinationAdapter
from ..exceptions import MailcowError, APIError, ConnectionError
from ..utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)


class MailcowDestination(DestinationAdapter):
    """Mailcow destination system adapter using REST API."""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Mailcow destination.

        Args:
            config: Mailcow configuration dictionary
        """
        self.config = config
        self.api_config = config['api']

        self.api_url = self.api_config['url'].rstrip('/')
        self.api_key = self.api_config['api_key']
        self.timeout = self.api_config.get('timeout', 30)
        self.verify_ssl = self.api_config.get('verify_ssl', True)

        # Set up session
        self.session = requests.Session()
        self.session.headers.update({
            'X-API-Key': self.api_key,
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })

        if not self.verify_ssl:
            # Disable SSL warnings if verification is disabled
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    def test_connection(self) -> bool:
        """
        Test connection to Mailcow API.

        Returns:
            True if connection successful
        """
        try:
            # Try to get API version or system info
            response = self._make_request('GET', '/api/v1/get/status/containers')

            if response.status_code == 200:
                logger.info("Mailcow API connection test successful")
                return True
            else:
                logger.error(f"Mailcow API returned status {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Mailcow API connection test failed: {e}")
            return False

    # Domain Operations

    def domain_exists(self, domain: str) -> bool:
        """
        Check if a domain exists in Mailcow.

        Args:
            domain: Domain name

        Returns:
            True if domain exists
        """
        try:
            response = self._make_request('GET', f'/api/v1/get/domain/{domain}')

            if response.status_code == 200:
                data = response.json()
                # Check if response contains the domain
                return bool(data and (isinstance(data, list) and len(data) > 0 or isinstance(data, dict)))
            elif response.status_code == 404:
                return False
            else:
                logger.warning(f"Unexpected status code checking domain {domain}: {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Error checking if domain exists: {e}")
            return False

    @retry_with_backoff(max_attempts=3, exceptions=(APIError, ConnectionError))
    def create_domain(self, domain: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a domain in Mailcow.

        Args:
            domain: Domain name
            attributes: Domain attributes

        Returns:
            API response data

        Raises:
            MailcowError: If domain creation fails
        """
        payload = {
            'domain': domain,
            'active': attributes.get('active', 1),
            'quota': attributes.get('quota', 10240),  # 10GB default
            'mailboxes': attributes.get('mailboxes', 100),
            'maxquota': attributes.get('maxquota', 10240),
            'restart_sogo': attributes.get('restart_sogo', 1)
        }

        response = self._make_request('POST', '/api/v1/add/domain', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            logger.info(f"Successfully created domain: {domain}")
            return data
        elif response.status_code == 409:
            # Already exists
            logger.info(f"Domain {domain} already exists")
            return self.get_domain(domain)
        else:
            error_msg = self._extract_error_message(response)
            raise MailcowError(f"Failed to create domain {domain}: {error_msg}")

    def get_domain(self, domain: str) -> Dict[str, Any]:
        """
        Get domain details from Mailcow.

        Args:
            domain: Domain name

        Returns:
            Domain data dictionary

        Raises:
            MailcowError: If domain not found
        """
        response = self._make_request('GET', f'/api/v1/get/domain/{domain}')

        if response.status_code == 200:
            data = response.json()
            # Return first item if it's a list
            if isinstance(data, list) and len(data) > 0:
                return data[0]
            return data
        else:
            raise MailcowError(f"Failed to get domain {domain}: HTTP {response.status_code}")

    # Mailbox Operations

    def mailbox_exists(self, email: str) -> bool:
        """
        Check if a mailbox exists in Mailcow.

        Args:
            email: Email address

        Returns:
            True if mailbox exists
        """
        try:
            response = self._make_request('GET', f'/api/v1/get/mailbox/{email}')

            if response.status_code == 200:
                data = response.json()
                return bool(data and (isinstance(data, list) and len(data) > 0 or isinstance(data, dict)))
            elif response.status_code == 404:
                return False
            else:
                logger.warning(f"Unexpected status code checking mailbox {email}: {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Error checking if mailbox exists: {e}")
            return False

    @retry_with_backoff(max_attempts=3, exceptions=(APIError, ConnectionError))
    def create_mailbox(self, email: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a mailbox in Mailcow.

        Args:
            email: Email address
            attributes: Mailbox attributes

        Returns:
            API response data

        Raises:
            MailcowError: If mailbox creation fails
        """
        local_part, domain = email.split('@', 1)

        payload = {
            'local_part': local_part,
            'domain': domain,
            'name': attributes.get('name', local_part),
            'quota': attributes.get('quota', 5120),  # 5GB default
            'active': attributes.get('active', 1),
        }

        # Password handling - use hash if available, otherwise plain password
        if attributes.get('password_hash'):
            # Try to use hashed password
            payload['password'] = attributes['password_hash']
            payload['password2'] = attributes['password_hash']
        elif attributes.get('password'):
            payload['password'] = attributes['password']
            payload['password2'] = attributes['password']
        else:
            raise MailcowError(f"No password provided for mailbox {email}")

        # Force password update on first login if needed
        if attributes.get('force_pw_update'):
            payload['force_pw_update'] = 1

        response = self._make_request('POST', '/api/v1/add/mailbox', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            logger.info(f"Successfully created mailbox: {email}")
            return data
        elif response.status_code == 409:
            # Already exists
            logger.info(f"Mailbox {email} already exists")
            return self.get_mailbox(email)
        else:
            error_msg = self._extract_error_message(response)
            raise MailcowError(f"Failed to create mailbox {email}: {error_msg}")

    def get_mailbox(self, email: str) -> Dict[str, Any]:
        """
        Get mailbox details from Mailcow.

        Args:
            email: Email address

        Returns:
            Mailbox data dictionary

        Raises:
            MailcowError: If mailbox not found
        """
        response = self._make_request('GET', f'/api/v1/get/mailbox/{email}')

        if response.status_code == 200:
            data = response.json()
            # Return first item if it's a list
            if isinstance(data, list) and len(data) > 0:
                return data[0]
            return data
        else:
            raise MailcowError(f"Failed to get mailbox {email}: HTTP {response.status_code}")

    # Alias Operations

    def alias_exists(self, alias: str) -> bool:
        """
        Check if an alias exists in Mailcow.

        Args:
            alias: Alias email address

        Returns:
            True if alias exists
        """
        try:
            # Get all aliases and check if this one exists
            response = self._make_request('GET', '/api/v1/get/alias/all')

            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    return any(item.get('address') == alias for item in data)
                return False
            else:
                logger.warning(f"Unexpected status code checking alias {alias}: {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Error checking if alias exists: {e}")
            return False

    @retry_with_backoff(max_attempts=3, exceptions=(APIError, ConnectionError))
    def create_alias(self, alias: str, target: Union[str, List[str]], attributes: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Create an alias in Mailcow.

        Args:
            alias: Alias email address
            target: Target email address (single string) OR list of target addresses (for distribution lists)
            attributes: Additional alias attributes

        Returns:
            API response data

        Raises:
            MailcowError: If alias creation fails
        """
        if attributes is None:
            attributes = {}

        # Build goto field - handle both single and multiple targets
        if isinstance(target, list):
            # Multiple recipients (distribution list)
            if not target:
                raise MailcowError(f"Target list for alias {alias} cannot be empty")

            # Validate each email
            for email in target:
                if not email or '@' not in email:
                    raise MailcowError(f"Invalid target email in list: {email}")

            # Join with commas (NO SPACES - Mailcow requirement)
            goto_str = ','.join(target)
            logger.debug(f"Creating alias {alias} with {len(target)} recipients")
        elif isinstance(target, str):
            # Single recipient
            if not target or '@' not in target:
                raise MailcowError(f"Invalid target email: {target}")
            goto_str = target
        else:
            raise MailcowError(f"Invalid target type for alias {alias}: {type(target)}")

        payload = {
            'address': alias,
            'goto': goto_str,
            'active': attributes.get('active', 1),
        }

        response = self._make_request('POST', '/api/v1/add/alias', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            if isinstance(target, list):
                logger.info(f"Successfully created alias: {alias} -> {len(target)} recipients")
            else:
                logger.info(f"Successfully created alias: {alias} -> {target}")
            return data
        elif response.status_code == 409:
            # Already exists
            logger.info(f"Alias {alias} already exists")
            return self.get_alias(alias)
        else:
            error_msg = self._extract_error_message(response)
            raise MailcowError(f"Failed to create alias {alias}: {error_msg}")

    def get_alias(self, alias: str) -> Dict[str, Any]:
        """
        Get alias details from Mailcow.

        Args:
            alias: Alias email address

        Returns:
            Alias data dictionary

        Raises:
            MailcowError: If alias not found
        """
        response = self._make_request('GET', '/api/v1/get/alias/all')

        if response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                for item in data:
                    if item.get('address') == alias:
                        return item
            raise MailcowError(f"Alias {alias} not found")
        else:
            raise MailcowError(f"Failed to get alias {alias}: HTTP {response.status_code}")

    def get_aliases_for_mailbox(self, email: str) -> List[Dict[str, Any]]:
        """
        Get all aliases for a specific mailbox.

        Args:
            email: Target email address

        Returns:
            List of alias dictionaries
        """
        response = self._make_request('GET', '/api/v1/get/alias/all')

        if response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                return [item for item in data if item.get('goto') == email]
            return []
        else:
            logger.warning(f"Failed to get aliases for {email}: HTTP {response.status_code}")
            return []

    # Helper Methods

    def _make_request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """
        Make an API request to Mailcow.

        Args:
            method: HTTP method
            endpoint: API endpoint
            **kwargs: Additional arguments for requests

        Returns:
            Response object

        Raises:
            APIError: If request fails
            ConnectionError: If connection fails
        """
        url = urljoin(self.api_url, endpoint)

        try:
            response = self.session.request(
                method=method,
                url=url,
                timeout=self.timeout,
                verify=self.verify_ssl,
                **kwargs
            )

            # Log request details (sanitize sensitive data)
            logger.debug(f"{method} {url} - Status: {response.status_code}")

            # Handle rate limiting
            if response.status_code == 429:
                raise APIError("Rate limited by Mailcow API", status_code=429)

            return response

        except requests.exceptions.Timeout:
            raise ConnectionError(f"Request to Mailcow API timed out")
        except requests.exceptions.ConnectionError as e:
            raise ConnectionError(f"Failed to connect to Mailcow API: {e}")
        except requests.exceptions.RequestException as e:
            raise APIError(f"API request failed: {e}")

    def _extract_error_message(self, response: requests.Response) -> str:
        """
        Extract error message from API response.

        Args:
            response: Response object

        Returns:
            Error message string
        """
        try:
            data = response.json()

            if isinstance(data, dict):
                # Try common error message fields
                for key in ['message', 'error', 'msg', 'detail']:
                    if key in data:
                        return str(data[key])

                # Return whole dict as string
                return str(data)

            return str(data)

        except Exception:
            return response.text or f"HTTP {response.status_code}"
