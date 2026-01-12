# Coding Conventions

**Analysis Date:** 2026-01-13

## Naming Patterns

**Files:**
- snake_case for all Python files (`state_manager.py`, `account_sync.py`)
- `__init__.py` for package initialization
- `__main__.py` for package entry point
- No test files currently (tests directory empty)

**Functions:**
- snake_case for all functions (`connect()`, `get_all_domains()`, `migrate_account()`)
- No async prefix convention (standard async/await syntax)
- No special prefix for private functions (rely on underscore prefix)

**Variables:**
- snake_case for variables (`db_path`, `ssh_client`, `max_attempts`)
- UPPER_SNAKE_CASE for module-level constants (not frequently used)
- No underscore prefix for private (Python convention _private_var when needed)

**Classes:**
- PascalCase for all classes (`StateManager`, `ZimbraSource`, `MigrationOrchestrator`)
- No prefix for interfaces/abstract classes (use base.py naming: `SourceAdapter`, `DestinationAdapter`)

**Types:**
- Type hints used extensively throughout codebase
- Standard typing module imports (`List`, `Dict`, `Any`, `Optional`)
- No custom type aliases observed

## Code Style

**Formatting:**
- No formatter configuration detected (no .prettierrc, .black.toml, etc.)
- Inferred from code: 4 space indentation (Python standard)
- Double quotes for strings (from observed code samples)
- Lines appear to follow ~80-100 character limit

**Linting:**
- No linter configuration files found (no .pylintrc, .flake8, setup.cfg with flake8, etc.)
- Code follows PEP 8 conventions based on manual inspection

**Documentation:**
- Module-level docstrings at top of every file (triple-quoted strings)
- Class docstrings describe purpose
- Function docstrings use Google style (Args:, Returns:, Raises:)
- Example from `migrator/sources/zimbra.py`:
  ```python
  """
  Zimbra source adapter for extracting domains, accounts, and data.

  Uses SSH and Zimbra CLI tools (zmprov) to extract information.
  """
  ```

## Import Organization

**Order:**
1. Standard library imports (`import logging`, `import re`, `from datetime import datetime`)
2. Third-party imports (`from colorama import init`, `import paramiko`)
3. Relative imports from same package (`from .base import SourceAdapter`, `from ..utils.ssh import SSHClient`)

**Grouping:**
- Blank line between each import group
- No apparent alphabetical sorting within groups
- Relative imports use explicit relative syntax (`.` and `..`)

**Path Aliases:**
- No path aliases (standard relative imports only)

## Error Handling

**Patterns:**
- Exception-based error handling throughout
- Custom exception hierarchy in `migrator/exceptions.py`
- Try/except blocks at API boundaries (SSH calls, API calls, database operations)
- Example from `migrator/sources/zimbra.py`:
  ```python
  try:
      self.ssh_client.connect()
      logger.info("Connected to Zimbra server")
  except Exception as e:
      raise ConnectionError(f"Failed to connect to Zimbra: {e}")
  ```

**Error Types:**
- Custom exceptions: `ConfigurationError`, `MigrationException`, `ZimbraError`, `ConnectionError`, `ValidationError`, `DatabaseError`
- All inherit from base exception classes
- Exceptions raised with descriptive messages including context

**Logging:**
- Log before raising exceptions (logger.error or logger.warning)
- Exception chaining used (raise X from Y pattern likely, though not observed in samples)

## Logging

**Framework:**
- Python standard library logging module
- Logger instantiated per module: `logger = logging.getLogger(__name__)`
- Levels used: DEBUG, INFO, WARNING, ERROR, CRITICAL

**Patterns:**
- Structured logging with context in messages
- Example: `logger.info("Connected to Zimbra server")`
- Colorama used for console output in CLI (separate from logging)
- Configuration centralized in `migrator/utils/logging.py`

## Comments

**When to Comment:**
- Module-level docstrings explain file purpose
- Class docstrings explain class responsibility
- Function docstrings document parameters, return values, exceptions
- Inline comments rare (code generally self-documenting)

**Docstring Style:**
- Google-style docstrings (Args:, Returns:, Raises: sections)
- Example from `migrator/db/state_manager.py`:
  ```python
  def __init__(self, db_path: str):
      """
      Initialize StateManager.

      Args:
          db_path: Path to SQLite database file
      """
  ```

**TODO Comments:**
- Format not observed in sample code
- Likely standard: `# TODO: description` if present

## Function Design

**Size:**
- Functions appear reasonably sized (not observed >100 lines in samples)
- Extract helpers for complex operations

**Parameters:**
- Type hints on all parameters
- Use `Dict[str, Any]` for configuration dictionaries
- Optional parameters typed as `Optional[T]`
- Example: `def __init__(self, config: Dict[str, Any]):`

**Return Values:**
- Type hints on all return values (including `-> None`)
- Explicit returns, no implicit undefined
- Example: `def connect(self) -> None:`

## Module Design

**Exports:**
- Implicit exports (no `__all__` definitions observed)
- Classes and functions defined at module level are public
- Private items use underscore prefix convention

**Package Structure:**
- `__init__.py` files typically minimal or empty
- Package metadata in root `__init__.py` (`__version__`, `__author__`)
- No barrel file pattern (direct imports from modules)

**Circular Dependencies:**
- Avoided through clear layering (adapters → sync → orchestrator → CLI)
- Base classes in separate files to break cycles

## Type Hints

**Usage:**
- Type hints used extensively throughout codebase
- Function parameters: Always typed
- Return values: Always typed
- Variables: Typed when not obvious from assignment
- Generic types from typing module: `List[str]`, `Dict[str, Any]`, `Optional[int]`

**Patterns:**
- `Dict[str, Any]` for configuration objects
- `Optional[T]` for nullable values
- `List[T]` for lists of specific types

## Class Design

**Initialization:**
- `__init__` methods clearly documented
- Configuration passed as dictionaries
- Dependencies injected in constructor

**Methods:**
- Public methods: no prefix
- Private methods: single underscore prefix (Python convention)
- No property decorators observed in samples

**Inheritance:**
- Abstract base classes in `base.py` files
- Concrete implementations in separate files
- Example: `SourceAdapter` (base) → `ZimbraSource` (implementation)

---

*Convention analysis: 2026-01-13*
*Update when patterns change*
