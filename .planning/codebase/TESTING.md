# Testing Patterns

**Analysis Date:** 2026-01-13

## Test Framework

**Runner:**
- Not currently configured (no test framework installed)
- Recommended: pytest (common Python testing framework)

**Assertion Library:**
- Not applicable (no tests implemented)
- Default would be pytest assertions or unittest assertions

**Run Commands:**
```bash
# No test commands currently available
# When implemented, typical Python test commands would be:
pytest                           # Run all tests (if pytest added)
python -m unittest discover      # Run all tests (if using unittest)
pytest tests/                    # Run tests in tests/ directory
pytest -v                        # Verbose output
pytest --cov=migrator           # Coverage report (requires pytest-cov)
```

## Test File Organization

**Location:**
- `tests/` directory exists but is empty (only `.gitkeep` file)
- No test files currently implemented

**Naming:**
- Expected pattern: `test_*.py` (pytest convention)
- Alternative: `*_test.py` (also valid)

**Structure:**
- No structure currently (empty directory)
- Recommended structure when implemented:
```
tests/
  config/
    test_loader.py
    test_validator.py
  db/
    test_state_manager.py
    test_schema.py
  sources/
    test_zimbra.py
  destinations/
    test_mailcow.py
  sync/
    test_orchestrator.py
    test_domain_sync.py
    test_account_sync.py
    test_mail_sync.py
  utils/
    test_ssh.py
    test_validators.py
    test_retry.py
```

## Test Structure

**Suite Organization:**
Not implemented. Typical Python pattern would be:

```python
import pytest
from migrator.db.state_manager import StateManager

class TestStateManager:
    """Tests for StateManager class."""

    def setup_method(self):
        """Setup for each test method."""
        self.db_path = ":memory:"  # In-memory SQLite for tests
        self.state = StateManager(self.db_path)
        self.state.connect()
        self.state.init_database()

    def teardown_method(self):
        """Cleanup after each test method."""
        self.state.disconnect()

    def test_connect_creates_database(self):
        """Test that connect creates database file."""
        # arrange, act, assert pattern
        assert self.state.connection is not None

    def test_add_domain_stores_domain(self):
        """Test that add_domain stores domain in database."""
        # arrange
        domain = "example.com"

        # act
        self.state.add_domain(domain, "source_id_123")

        # assert
        domains = self.state.get_all_domains()
        assert len(domains) == 1
        assert domains[0]['name'] == domain
```

**Patterns:**
- Not established (no tests implemented)
- Recommended: pytest fixtures for setup/teardown, arrange/act/assert structure

## Mocking

**Framework:**
- Not implemented
- Recommended: pytest-mock or unittest.mock

**Patterns:**
Not implemented. When added, recommended patterns:

```python
from unittest.mock import Mock, patch

def test_zimbra_connect_with_ssh_failure(mocker):
    """Test that ZimbraSource handles SSH connection failure."""
    # Mock SSHClient
    mock_ssh = mocker.patch('migrator.sources.zimbra.SSHClient')
    mock_ssh.return_value.connect.side_effect = Exception("Connection refused")

    # Create ZimbraSource and attempt connect
    zimbra = ZimbraSource(config)

    # Should raise ConnectionError
    with pytest.raises(ConnectionError):
        zimbra.connect()
```

**What to Mock:**
- External systems: SSH connections (paramiko), HTTP requests (requests library)
- File system operations when not testing file I/O
- Time/dates for deterministic tests
- Database connections (use in-memory SQLite for faster tests)

**What NOT to Mock:**
- Internal business logic (StateManager methods, sync logic)
- Simple utilities and validators
- Data structures and models

## Fixtures and Factories

**Test Data:**
Not implemented. Recommended patterns:

```python
import pytest

@pytest.fixture
def sample_config():
    """Provide sample configuration for tests."""
    return {
        'zimbra': {
            'ssh': {
                'host': 'test-zimbra.example.com',
                'port': 22,
                'username': 'testuser'
            }
        },
        'mailcow': {
            'api': {
                'url': 'https://test-mailcow.example.com/api/v1',
                'api_key': 'test_key_123'
            }
        }
    }

@pytest.fixture
def temp_database(tmp_path):
    """Provide temporary database for tests."""
    db_path = tmp_path / "test.db"
    return str(db_path)
```

**Location:**
- Recommended: `tests/fixtures.py` for shared fixtures
- Recommended: `tests/conftest.py` for pytest configuration and global fixtures

## Coverage

**Requirements:**
- No coverage target set (no tests implemented)
- Recommended: 80%+ line coverage for critical paths

**Configuration:**
- No coverage configuration
- Recommended: pytest-cov plugin with .coveragerc or setup.cfg configuration

**View Coverage:**
```bash
# When implemented:
pytest --cov=migrator --cov-report=html
# Open htmlcov/index.html in browser
```

## Test Types

**Unit Tests:**
- Not implemented
- Recommended scope: Test single function/class in isolation
- Mocking: Mock all external dependencies (SSH, API, filesystem, database)
- Examples to implement: StateManager methods, validators, retry logic

**Integration Tests:**
- Not implemented
- Recommended scope: Test multiple modules together
- Mocking: Mock only external systems (SSH, API), use real StateManager with in-memory DB
- Examples to implement: Full sync flow with mocked adapters

**End-to-End Tests:**
- Not implemented
- Recommended scope: Full migration workflow
- Mocking: Minimal (only real Zimbra/Mailcow servers)
- Challenge: Requires test Zimbra and Mailcow environments
- Alternative: Use recorded fixtures for adapter responses

## Common Patterns

**Async Testing:**
Not applicable (no async/await in current codebase)

**Error Testing:**
Not implemented. Recommended pattern:

```python
def test_validator_raises_on_invalid_email():
    """Test that validate_email_address raises on invalid input."""
    with pytest.raises(ValidationError, match="Invalid email"):
        validate_email_address("not-an-email")

def test_ssh_client_raises_on_connection_failure():
    """Test that SSHClient raises ConnectionError on failure."""
    client = SSHClient(host="invalid-host", username="test")
    with pytest.raises(ConnectionError):
        client.connect()
```

**Fixture Testing:**
Not implemented. Would use pytest fixtures and parametrize:

```python
@pytest.mark.parametrize("email,expected", [
    ("user@example.com", True),
    ("invalid", False),
    ("@example.com", False),
    ("user@", False),
])
def test_email_validation(email, expected):
    """Test email validation with various inputs."""
    if expected:
        validate_email_address(email)  # Should not raise
    else:
        with pytest.raises(ValidationError):
            validate_email_address(email)
```

## Testing Infrastructure

**Database Testing:**
- Recommendation: Use in-memory SQLite (`:memory:`) for fast tests
- Recommendation: Create fresh database per test (setup_method or fixture)
- Recommendation: Test with sample data factories

**External Service Testing:**
- Recommendation: Mock SSH and API calls in unit tests
- Recommendation: Use VCR.py or similar for recording/replaying API interactions
- Recommendation: Provide Docker Compose setup for integration testing with real services

**Configuration Testing:**
- Recommendation: Test with various config file formats
- Recommendation: Test environment variable override behavior
- Recommendation: Test validation error messages

## Documentation

A `TESTING_GUIDE.md` file exists in the project root with testing procedures and guidelines. This should be consulted when implementing tests.

---

*Testing analysis: 2026-01-13*
*Update when test patterns are established*

## Notes

**Current State:** No tests implemented. Empty `tests/` directory exists as placeholder.

**Priority Areas for Testing:**
1. StateManager - Critical for data integrity
2. Configuration validation - Prevent runtime errors
3. Adapters (ZimbraSource, MailcowDestination) - Complex external interactions
4. Sync modules - Core business logic
5. Validators and utilities - Foundation for data quality

**Testing Challenges:**
- Requires test Zimbra and Mailcow environments for integration tests
- SSH and API mocking needed for unit tests
- Long-running operations (mail sync) need timeout handling in tests
