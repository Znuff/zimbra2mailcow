"""
Entry point for running the migrator as a module.

This allows the tool to be run with:
    python -m migrator [arguments]
"""

from .cli import main

if __name__ == '__main__':
    main()
