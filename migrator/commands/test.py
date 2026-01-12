"""
Connection testing commands.

Handles --test-zimbra and --test-mailcow commands for validating connectivity.
"""

import traceback

from ..config.loader import ConfigLoader
from ..sources.zimbra import ZimbraSource
from ..destinations.mailcow import MailcowDestination
from ..exceptions import ConfigurationError
from .utils import print_success, print_error, print_info


class TestCommand:
    """Handles connection testing operations."""

    @staticmethod
    def test_zimbra(config_path: str) -> int:
        """
        Test connection to Zimbra server.

        Args:
            config_path: Path to configuration file

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        try:
            print_info("Testing Zimbra connection...")

            # Load configuration
            loader = ConfigLoader(config_path)
            config = loader.load()

            # Create Zimbra adapter
            zimbra = ZimbraSource(config['zimbra'])

            # Test connection
            success = zimbra.test_connection()

            if success:
                print_success("Zimbra connection test PASSED")
                print_info(f"  Host: {config['zimbra']['ssh']['host']}")
                print_info(f"  User: {config['zimbra']['ssh']['username']}")
                return 0
            else:
                print_error("Zimbra connection test FAILED")
                return 1

        except ConfigurationError as e:
            print_error(f"Configuration error: {e}")
            return 1
        except Exception as e:
            print_error(f"Connection test failed: {e}")
            traceback.print_exc()
            return 1

    @staticmethod
    def test_mailcow(config_path: str) -> int:
        """
        Test connection to Mailcow API.

        Args:
            config_path: Path to configuration file

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        try:
            print_info("Testing Mailcow connection...")

            # Load configuration
            loader = ConfigLoader(config_path)
            config = loader.load()

            # Create Mailcow adapter
            mailcow = MailcowDestination(config['mailcow'])

            # Test connection
            success = mailcow.test_connection()

            if success:
                print_success("Mailcow connection test PASSED")
                print_info(f"  URL: {config['mailcow']['api']['url']}")
                return 0
            else:
                print_error("Mailcow connection test FAILED")
                return 1

        except ConfigurationError as e:
            print_error(f"Configuration error: {e}")
            return 1
        except Exception as e:
            print_error(f"Connection test failed: {e}")
            traceback.print_exc()
            return 1
