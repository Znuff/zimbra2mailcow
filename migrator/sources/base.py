"""
Base class for source system adapters.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class SourceAdapter(ABC):
    """Abstract base class for source system adapters."""

    @abstractmethod
    def connect(self) -> None:
        """Establish connection to the source system."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close connection to the source system."""
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        """Test connection to the source system."""
        pass

    @abstractmethod
    def get_all_domains(self) -> List[str]:
        """Get list of all domains."""
        pass

    @abstractmethod
    def get_domain_details(self, domain: str) -> Dict[str, Any]:
        """Get detailed information about a domain."""
        pass

    @abstractmethod
    def get_all_accounts(self, domain: Optional[str] = None) -> List[str]:
        """Get list of all accounts, optionally filtered by domain."""
        pass

    @abstractmethod
    def get_account_details(self, email: str) -> Dict[str, Any]:
        """Get detailed information about an account."""
        pass

    @abstractmethod
    def get_account_password(self, email: str, account_details: Optional[Dict[str, Any]] = None) -> Dict[str, Optional[str]]:
        """Get account password hash and scheme."""
        pass
