"""
Shared utilities for CLI commands.

Provides colored output functions and common helper methods.
"""

from colorama import Fore, Style


def print_success(message: str) -> None:
    """Print a success message in green."""
    print(f"{Fore.GREEN}{message}{Style.RESET_ALL}")


def print_error(message: str) -> None:
    """Print an error message in red."""
    print(f"{Fore.RED}{message}{Style.RESET_ALL}")


def print_warning(message: str) -> None:
    """Print a warning message in yellow."""
    print(f"{Fore.YELLOW}{message}{Style.RESET_ALL}")


def print_info(message: str) -> None:
    """Print an info message in cyan."""
    print(f"{Fore.CYAN}{message}{Style.RESET_ALL}")


def format_bytes(bytes_val: int) -> str:
    """
    Format bytes into human-readable string.

    Args:
        bytes_val: Number of bytes

    Returns:
        Formatted string (e.g., "1.23 GB", "456.78 MB")
    """
    mb = bytes_val / (1024 * 1024)
    gb = mb / 1024

    if gb > 1:
        return f"{gb:.2f} GB"
    else:
        return f"{mb:.2f} MB"


def load_accounts_from_file(file_path: str, logger) -> list:
    """
    Load account email addresses from a file.

    Args:
        file_path: Path to file with one email per line
        logger: Logger instance for logging

    Returns:
        List of email addresses

    Raises:
        Exception: If file cannot be read
    """
    try:
        with open(file_path, 'r') as f:
            accounts = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        logger.info(f"Loaded {len(accounts)} accounts from {file_path}")
        return accounts
    except Exception as e:
        print_error(f"Failed to load accounts from file: {e}")
        raise
