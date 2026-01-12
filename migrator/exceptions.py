"""
Custom exceptions for the migration tool.
"""


class MigrationException(Exception):
    """Base exception for all migration-related errors."""
    pass


class ConfigurationError(MigrationException):
    """Raised when there's an error in the configuration."""
    pass


class ConnectionError(MigrationException):
    """Raised when connection to source or destination fails."""
    pass


class AuthenticationError(MigrationException):
    """Raised when authentication fails."""
    pass


class ValidationError(MigrationException):
    """Raised when data validation fails."""
    pass


class APIError(MigrationException):
    """Raised when API requests fail."""

    def __init__(self, message, status_code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class ZimbraError(MigrationException):
    """Raised when Zimbra operations fail."""
    pass


class MailcowError(MigrationException):
    """Raised when Mailcow operations fail."""
    pass


class SyncError(MigrationException):
    """Raised when synchronization operations fail."""
    pass


class DatabaseError(MigrationException):
    """Raised when database operations fail."""
    pass
