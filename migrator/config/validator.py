"""
Configuration validators.
"""

from email_validator import validate_email, EmailNotValidError
from ..exceptions import ValidationError


def validate_email_address(email: str) -> bool:
    """
    Validate email address format.

    Args:
        email: Email address to validate

    Returns:
        True if valid

    Raises:
        ValidationError: If email is invalid
    """
    try:
        validate_email(email, check_deliverability=False)
        return True
    except EmailNotValidError as e:
        raise ValidationError(f"Invalid email address '{email}': {e}")


def validate_domain(domain: str) -> bool:
    """
    Validate domain name format.

    Args:
        domain: Domain name to validate

    Returns:
        True if valid

    Raises:
        ValidationError: If domain is invalid
    """
    if not domain or not isinstance(domain, str):
        raise ValidationError("Domain must be a non-empty string")

    # Basic domain validation
    if '.' not in domain:
        raise ValidationError(f"Invalid domain '{domain}': must contain at least one dot")

    if domain.startswith('.') or domain.endswith('.'):
        raise ValidationError(f"Invalid domain '{domain}': cannot start or end with dot")

    # Check for invalid characters
    valid_chars = set('abcdefghijklmnopqrstuvwxyz0123456789.-')
    if not all(c.lower() in valid_chars for c in domain):
        raise ValidationError(f"Invalid domain '{domain}': contains invalid characters")

    return True
