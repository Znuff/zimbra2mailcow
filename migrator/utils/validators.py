"""
Validation utilities.
"""

from email_validator import validate_email, EmailNotValidError
from ..exceptions import ValidationError


def validate_email_address(email: str, check_deliverability: bool = False) -> str:
    """
    Validate and normalize email address.

    Args:
        email: Email address to validate
        check_deliverability: Whether to check if domain exists

    Returns:
        Normalized email address

    Raises:
        ValidationError: If email is invalid
    """
    try:
        validated = validate_email(email, check_deliverability=check_deliverability)
        return validated.email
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

    if '..' in domain:
        raise ValidationError(f"Invalid domain '{domain}': cannot contain consecutive dots")

    # Check length
    if len(domain) > 253:
        raise ValidationError(f"Invalid domain '{domain}': too long (max 253 characters)")

    # Check each label
    labels = domain.split('.')
    for label in labels:
        if not label:
            raise ValidationError(f"Invalid domain '{domain}': empty label")

        if len(label) > 63:
            raise ValidationError(f"Invalid domain '{domain}': label too long (max 63 characters)")

        if label.startswith('-') or label.endswith('-'):
            raise ValidationError(f"Invalid domain '{domain}': label cannot start or end with hyphen")

    # Check for invalid characters
    valid_chars = set('abcdefghijklmnopqrstuvwxyz0123456789.-')
    if not all(c.lower() in valid_chars for c in domain):
        raise ValidationError(f"Invalid domain '{domain}': contains invalid characters")

    return True


def is_valid_password_hash(hash_str: str) -> bool:
    """
    Check if string looks like a password hash.

    Args:
        hash_str: Password hash string

    Returns:
        True if it looks like a hash
    """
    if not hash_str or not isinstance(hash_str, str):
        return False

    # Check for common hash prefixes
    hash_prefixes = ['{SSHA}', '{SHA}', '{MD5}', '{CRYPT}', '{PLAIN}', '$']

    return any(hash_str.startswith(prefix) for prefix in hash_prefixes)
