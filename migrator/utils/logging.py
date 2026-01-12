"""
Logging configuration and utilities.
"""

import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Optional

from colorama import init as colorama_init, Fore, Style


# Initialize colorama for cross-platform colored output
colorama_init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output for console."""

    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.RED + Style.BRIGHT,
    }

    def format(self, record):
        """Format log record with color."""
        # Add color to level name
        level_color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{level_color}{record.levelname}{Style.RESET_ALL}"

        return super().format(record)


def setup_logging(config: dict) -> logging.Logger:
    """
    Set up logging with file and console handlers.

    Args:
        config: Logging configuration dictionary

    Returns:
        Configured root logger
    """
    # Get configuration
    log_level = config.get('level', 'INFO').upper()
    log_file = config.get('file', 'logs/migration.log')
    console_enabled = config.get('console', True)
    console_level = config.get('console_level', 'INFO').upper()

    # Create logs directory if it doesn't exist
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Get root logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)  # Capture all levels, handlers will filter

    # Remove existing handlers
    logger.handlers.clear()

    # File handler with rotation
    max_bytes = config.get('max_bytes', 10485760)  # 10MB default
    backup_count = config.get('backup_count', 5)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(getattr(logging, log_level))

    file_format = config.get('format', '%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    date_format = config.get('date_format', '%Y-%m-%d %H:%M:%S')

    file_formatter = logging.Formatter(file_format, datefmt=date_format)
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    # Console handler
    if console_enabled:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, console_level))

        # Use colored formatter for console
        console_formatter = ColoredFormatter(
            '%(levelname)s - %(message)s',
            datefmt=date_format
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name (usually __name__)

    Returns:
        Logger instance
    """
    return logging.getLogger(name)


def log_section(logger: logging.Logger, title: str, char: str = '=') -> None:
    """
    Log a section header.

    Args:
        logger: Logger instance
        title: Section title
        char: Character for the line
    """
    line = char * 60
    logger.info(line)
    logger.info(title.center(60))
    logger.info(line)


def sanitize_log_message(message: str, sensitive_fields: list = None) -> str:
    """
    Remove sensitive information from log messages.

    Args:
        message: Log message
        sensitive_fields: List of sensitive field names to redact

    Returns:
        Sanitized message
    """
    if sensitive_fields is None:
        sensitive_fields = ['password', 'passwd', 'pwd', 'secret', 'key', 'token', 'hash']

    sanitized = message
    for field in sensitive_fields:
        # Simple redaction - replace common patterns
        import re
        patterns = [
            (rf'({field}["\']?\s*[:=]\s*["\']?)([^"\'}}\s,]+)', r'\1[REDACTED]'),
            (rf'--{field}\s+(\S+)', rf'--{field} [REDACTED]'),
        ]

        for pattern, replacement in patterns:
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)

    return sanitized
