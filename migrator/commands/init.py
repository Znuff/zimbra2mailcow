"""
Database initialization command.

Handles the --init-db command for setting up the migration database.
"""

import traceback
from pathlib import Path
from typing import Optional

from ..config.loader import ConfigLoader
from ..db.state_manager import StateManager
from .utils import print_success, print_error, print_info


class InitCommand:
    """Handles database initialization operations."""

    @staticmethod
    def execute(config_path: Optional[str] = None) -> int:
        """
        Initialize the migration database.

        Args:
            config_path: Path to configuration file (optional)

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        try:
            print_info("Initializing migration database...")

            # Load config to get database path
            if config_path:
                loader = ConfigLoader(config_path)
                config = loader.load()
            else:
                loader = ConfigLoader()
                config = loader._get_default_config()

            db_path = config['database']['path']

            # Create database directory if needed
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

            # Initialize database
            with StateManager(db_path) as state:
                state.init_database()

            print_success(f"Database initialized successfully at: {db_path}")
            return 0

        except Exception as e:
            print_error(f"Failed to initialize database: {e}")
            traceback.print_exc()
            return 1
