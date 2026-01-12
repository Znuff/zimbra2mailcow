"""
Base class for destination system adapters.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class DestinationAdapter(ABC):
    """Abstract base class for destination system adapters."""

    @abstractmethod
    def test_connection(self) -> bool:
        """Test connection to the destination system."""
        pass

    @abstractmethod
    def domain_exists(self, domain: str) -> bool:
        """Check if a domain exists."""
        pass

    @abstractmethod
    def create_domain(self, domain: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        """Create a domain."""
        pass

    @abstractmethod
    def get_domain(self, domain: str) -> Dict[str, Any]:
        """Get domain details."""
        pass

    @abstractmethod
    def mailbox_exists(self, email: str) -> bool:
        """Check if a mailbox exists."""
        pass

    @abstractmethod
    def create_mailbox(self, email: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        """Create a mailbox."""
        pass

    @abstractmethod
    def get_mailbox(self, email: str) -> Dict[str, Any]:
        """Get mailbox details."""
        pass

    @abstractmethod
    def alias_exists(self, alias: str) -> bool:
        """Check if an alias exists."""
        pass

    @abstractmethod
    def create_alias(self, alias: str, target: str, attributes: Dict[str, Any] = None) -> Dict[str, Any]:
        """Create an alias."""
        pass

    @abstractmethod
    def get_alias(self, alias: str) -> Dict[str, Any]:
        """Get alias details."""
        pass
