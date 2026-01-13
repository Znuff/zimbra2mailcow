"""
Configuration loader with YAML file and environment variable support.

Loads configuration from YAML files with environment variable overrides.
"""

import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from dotenv import load_dotenv

from ..exceptions import ConfigurationError


class ConfigLoader:
    """Loads and manages configuration from YAML and environment variables."""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize ConfigLoader.

        Args:
            config_path: Path to YAML configuration file
        """
        self.config_path = config_path
        self.config = {}

        # Load environment variables from .env file if it exists
        load_dotenv()

    def load(self) -> Dict[str, Any]:
        """
        Load configuration from file and environment variables.

        Returns:
            Configuration dictionary

        Raises:
            ConfigurationError: If configuration is invalid or missing
        """
        # Load from YAML file if provided
        if self.config_path:
            self.config = self._load_yaml(self.config_path)
        else:
            # Use default configuration structure
            self.config = self._get_default_config()

        # Override with environment variables
        self._apply_env_overrides()

        # Validate configuration
        self._validate()

        return self.config

    def _load_yaml(self, path: str) -> Dict[str, Any]:
        """
        Load YAML configuration file.

        Args:
            path: Path to YAML file

        Returns:
            Configuration dictionary

        Raises:
            ConfigurationError: If file cannot be loaded
        """
        try:
            config_file = Path(path)
            if not config_file.exists():
                raise ConfigurationError(f"Configuration file not found: {path}")

            with open(config_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)

            if not config:
                raise ConfigurationError(f"Configuration file is empty: {path}")

            return config

        except yaml.YAMLError as e:
            raise ConfigurationError(f"Invalid YAML in configuration file: {e}")
        except Exception as e:
            raise ConfigurationError(f"Failed to load configuration: {e}")

    def _get_default_config(self) -> Dict[str, Any]:
        """
        Get default configuration structure.

        Returns:
            Default configuration dictionary
        """
        return {
            'zimbra': {
                'ssh': {
                    'host': None,
                    'port': 22,
                    'username': 'zimbra',
                    'password': None,
                    'key_file': None,
                    'timeout': 30
                },
                'tools': {
                    'zmprov': '/opt/zimbra/bin/zmprov',
                },
                'imap': {
                    'host': None,
                    'port': 993,
                    'ssl': True,
                    'admin_user': None,
                    'admin_password': None
                }
            },
            'mailcow': {
                'api': {
                    'url': None,
                    'api_key': None,
                    'timeout': 30,
                    'verify_ssl': True
                },
                'imap': {
                    'host': None,
                    'port': 993,
                    'ssl': True,
                    'master_user': None,
                    'master_password': None
                }
            },
            'migration': {
                'concurrent': {
                    'accounts': 5,
                    'mail_sync': 3
                },
                'retry': {
                    'max_attempts': 3,
                    'backoff_factor': 2
                },
                'mail_sync': {
                    'enabled': True,
                    'auto_sync': True,
                    'max_messages_threshold': 100000,
                    'imapsync_options': [
                        '--nofoldersizes',
                        '--useheader', 'Message-Id',
                        '--syncinternaldates',
                        '--skipcrossduplicates',
                        '--buffersize', '8192000'
                    ]
                },
                'filters': {
                    'exclude_domains': [],
                    'exclude_accounts': []
                },
                'passwords': {
                    'migrate_hashes': True,
                    'fallback_password': None,
                    'force_reset': True
                }
            },
            'database': {
                'path': 'data/migration.db',
                'backup_before_run': True
            },
            'logging': {
                'level': 'INFO',
                'file': 'logs/migration.log',
                'console': True,
                'console_level': 'INFO'
            }
        }

    def _apply_env_overrides(self) -> None:
        """Apply environment variable overrides to configuration."""

        # Zimbra SSH credentials
        if os.getenv('ZIMBRA_SSH_PASSWORD'):
            self.config['zimbra']['ssh']['password'] = os.getenv('ZIMBRA_SSH_PASSWORD')

        if os.getenv('ZIMBRA_SSH_HOST'):
            self.config['zimbra']['ssh']['host'] = os.getenv('ZIMBRA_SSH_HOST')

        if os.getenv('ZIMBRA_SSH_USERNAME'):
            self.config['zimbra']['ssh']['username'] = os.getenv('ZIMBRA_SSH_USERNAME')

        # Zimbra IMAP
        if os.getenv('ZIMBRA_ADMIN_USER'):
            self.config['zimbra']['imap']['admin_user'] = os.getenv('ZIMBRA_ADMIN_USER')

        if os.getenv('ZIMBRA_ADMIN_PASSWORD'):
            self.config['zimbra']['imap']['admin_password'] = os.getenv('ZIMBRA_ADMIN_PASSWORD')

        if os.getenv('ZIMBRA_IMAP_HOST'):
            self.config['zimbra']['imap']['host'] = os.getenv('ZIMBRA_IMAP_HOST')

        # Mailcow API
        if os.getenv('MAILCOW_API_KEY'):
            self.config['mailcow']['api']['api_key'] = os.getenv('MAILCOW_API_KEY')

        if os.getenv('MAILCOW_API_URL'):
            self.config['mailcow']['api']['url'] = os.getenv('MAILCOW_API_URL')

        if os.getenv('MAILCOW_IMAP_HOST'):
            self.config['mailcow']['imap']['host'] = os.getenv('MAILCOW_IMAP_HOST')

        # Mailcow IMAP master user (Dovecot)
        if os.getenv('MAILCOW_MASTER_USER'):
            self.config['mailcow']['imap']['master_user'] = os.getenv('MAILCOW_MASTER_USER')

        if os.getenv('MAILCOW_MASTER_PASSWORD'):
            self.config['mailcow']['imap']['master_password'] = os.getenv('MAILCOW_MASTER_PASSWORD')

        # Migration settings
        if os.getenv('MIGRATION_FALLBACK_PASSWORD'):
            self.config['migration']['passwords']['fallback_password'] = os.getenv('MIGRATION_FALLBACK_PASSWORD')

        if os.getenv('MIGRATION_DRY_RUN'):
            # Convert to boolean
            dry_run_str = os.getenv('MIGRATION_DRY_RUN', '').lower()
            self.config['migration']['dry_run'] = dry_run_str in ('true', '1', 'yes')

        # Database
        if os.getenv('DATABASE_PATH'):
            self.config['database']['path'] = os.getenv('DATABASE_PATH')

        # Logging
        if os.getenv('LOG_LEVEL'):
            self.config['logging']['level'] = os.getenv('LOG_LEVEL')

        if os.getenv('LOG_FILE'):
            self.config['logging']['file'] = os.getenv('LOG_FILE')

    def _validate(self) -> None:
        """
        Validate configuration.

        Raises:
            ConfigurationError: If required settings are missing
        """
        errors = []

        # Check Zimbra settings
        if not self.config['zimbra']['ssh']['host']:
            errors.append("Zimbra SSH host is required")

        if not self.config['zimbra']['ssh']['password'] and not self.config['zimbra']['ssh']['key_file']:
            errors.append("Zimbra SSH password or key_file is required")

        # Check Mailcow settings
        if not self.config['mailcow']['api']['url']:
            errors.append("Mailcow API URL is required")

        if not self.config['mailcow']['api']['api_key']:
            errors.append("Mailcow API key is required")

        # Check IMAP settings (for mail sync)
        if self.config['migration']['mail_sync']['enabled']:
            if not self.config['zimbra']['imap']['host']:
                errors.append("Zimbra IMAP host is required for mail sync")

            if not self.config['mailcow']['imap']['host']:
                errors.append("Mailcow IMAP host is required for mail sync")

        if errors:
            raise ConfigurationError("Configuration validation failed:\n  - " + "\n  - ".join(errors))

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Get configuration value by dot-notation path.

        Args:
            key_path: Dot-separated path (e.g., 'zimbra.ssh.host')
            default: Default value if key not found

        Returns:
            Configuration value or default
        """
        keys = key_path.split('.')
        value = self.config

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default

        return value

    def set(self, key_path: str, value: Any) -> None:
        """
        Set configuration value by dot-notation path.

        Args:
            key_path: Dot-separated path (e.g., 'zimbra.ssh.host')
            value: Value to set
        """
        keys = key_path.split('.')
        config = self.config

        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]

        config[keys[-1]] = value


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Convenience function to load configuration.

    Args:
        config_path: Path to YAML configuration file

    Returns:
        Configuration dictionary
    """
    loader = ConfigLoader(config_path)
    return loader.load()
