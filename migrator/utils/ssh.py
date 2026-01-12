"""
SSH connection utilities.
"""

import paramiko
import logging
from typing import Optional, Tuple
from pathlib import Path

from ..exceptions import ConnectionError, AuthenticationError

logger = logging.getLogger(__name__)


class SSHClient:
    """Wrapper around paramiko SSHClient with convenience methods."""

    def __init__(self, host: str, port: int = 22, username: str = 'root',
                 password: Optional[str] = None, key_file: Optional[str] = None,
                 timeout: int = 30):
        """
        Initialize SSH client.

        Args:
            host: SSH host
            port: SSH port
            username: Username
            password: Password (if not using key)
            key_file: Path to private key file
            timeout: Connection timeout in seconds
        """
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_file = key_file
        self.timeout = timeout
        self.client = None

    def connect(self) -> None:
        """
        Establish SSH connection.

        Raises:
            ConnectionError: If connection fails
            AuthenticationError: If authentication fails
        """
        try:
            self.client = paramiko.SSHClient()
            self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            connect_kwargs = {
                'hostname': self.host,
                'port': self.port,
                'username': self.username,
                'timeout': self.timeout,
            }

            # Use key file if provided, otherwise use password
            if self.key_file:
                key_path = Path(self.key_file).expanduser()
                if not key_path.exists():
                    raise ConnectionError(f"SSH key file not found: {self.key_file}")

                connect_kwargs['key_filename'] = str(key_path)
                logger.debug(f"Connecting to {self.host} with key file: {self.key_file}")
            elif self.password:
                connect_kwargs['password'] = self.password
                logger.debug(f"Connecting to {self.host} with password")
            else:
                raise ConnectionError("Either password or key_file must be provided")

            self.client.connect(**connect_kwargs)
            logger.info(f"Successfully connected to {self.host}")

        except paramiko.AuthenticationException as e:
            raise AuthenticationError(f"SSH authentication failed for {self.host}: {e}")
        except paramiko.SSHException as e:
            raise ConnectionError(f"SSH connection failed to {self.host}: {e}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to {self.host}: {e}")

    def disconnect(self) -> None:
        """Close SSH connection."""
        if self.client:
            self.client.close()
            self.client = None
            logger.debug(f"Disconnected from {self.host}")

    def execute(self, command: str, timeout: Optional[int] = None) -> Tuple[int, str, str]:
        """
        Execute a command via SSH.

        Args:
            command: Command to execute
            timeout: Command timeout in seconds (None for default)

        Returns:
            Tuple of (exit_code, stdout, stderr)

        Raises:
            ConnectionError: If not connected or execution fails
        """
        if not self.client:
            raise ConnectionError("Not connected to SSH server")

        try:
            logger.debug(f"Executing command: {command[:100]}...")  # Log first 100 chars

            stdin, stdout, stderr = self.client.exec_command(
                command,
                timeout=timeout or self.timeout
            )

            exit_code = stdout.channel.recv_exit_status()
            stdout_text = stdout.read().decode('utf-8', errors='replace')
            stderr_text = stderr.read().decode('utf-8', errors='replace')

            if exit_code != 0:
                logger.warning(f"Command exited with code {exit_code}")
                if stderr_text:
                    logger.debug(f"stderr: {stderr_text[:500]}")

            return exit_code, stdout_text, stderr_text

        except paramiko.SSHException as e:
            raise ConnectionError(f"Failed to execute command: {e}")
        except Exception as e:
            raise ConnectionError(f"Error executing command: {e}")

    def test_connection(self) -> bool:
        """
        Test SSH connection.

        Returns:
            True if connection successful
        """
        try:
            self.connect()
            exit_code, stdout, stderr = self.execute('echo "test"')
            return exit_code == 0 and 'test' in stdout
        except Exception as e:
            logger.error(f"SSH connection test failed: {e}")
            return False
        finally:
            self.disconnect()

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
