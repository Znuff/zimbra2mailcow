# ManageSieve Integration Documentation

**Created:** 2026-01-13
**Purpose:** Document the approach for integrating ManageSieve protocol to migrate Zimbra email forwarders to Mailcow Sieve filters

---

## Overview

Mailcow **does NOT provide a REST API** for Sieve filter management (as of late 2025). The only way to programmatically create email forwarders in Mailcow is via the **ManageSieve protocol** (RFC 5804), which runs on Dovecot port 4190.

This document outlines the integration approach discovered during Phase 1 research, including connection patterns, Sieve script generation, authentication strategies, and key pitfalls to avoid.

---

## Why ManageSieve?

**Key Finding:** Mailcow's REST API supports domains, mailboxes, aliases, DKIM, and many other features, but **Sieve filter management is notably absent**. This has been confirmed through community discussions (November 2025) and is a requested but unimplemented feature.

**Solution:** Use the ManageSieve protocol to directly communicate with Mailcow's Dovecot instance, which exposes ManageSieve on port 4190 by default.

---

## Architecture Overview

### Integration Flow

```
Zimbra Forwarder Data
        ↓
[Extract zimbraMailForwardingAddress]
        ↓
[Generate Sieve Script with sievelib]
        ↓
[Upload via ManageSieve protocol]
        ↓
Mailcow Dovecot Sieve Filter (Active)
```

### File Structure

```
migrator/
├── destinations/
│   └── mailcow.py          # Add ManageSieve methods here
├── sync/
│   └── forwarder_sync.py   # New forwarder sync module
└── utils/
    └── sieve_builder.py    # Sieve script generation utility
```

---

## Connection Pattern

### Pattern 1: ManageSieve Connection and Authentication

**What:** Connect to Mailcow's Dovecot ManageSieve service using user email credentials
**When to use:** For each user that needs forwarder migration

```python
from managesieve import MANAGESIEVE

# Connect to Mailcow's ManageSieve service
client = MANAGESIEVE(host="mailcow.example.com", port=4190)
client.connect()

# Authenticate with user's email credentials
# Uses same credentials as IMAP/SMTP
client.login(username="user@example.com", password="user_password")

# Upload Sieve script
client.putscript(scriptname="forwarders", scriptdata=sieve_script)
client.setactive("forwarders")

# Disconnect
client.logout()
```

**Important:** ManageSieve requires user authentication. See "Temporary Password Authentication Approach" below.

---

## Sieve Script Generation

### Pattern 2: Using sievelib for Script Generation

**What:** Use sievelib's `FiltersSet` to programmatically generate Sieve scripts
**When to use:** Always - never hand-roll Sieve syntax with f-strings

```python
from sievelib.factory import FiltersSet

# Create a filter set for forwarding
fs = FiltersSet("forwarders")

# Add a redirect rule (forwarding without keeping local copy)
# For Zimbra accounts with zimbraPrefMailLocalDeliveryDisabled=TRUE
fs.addfilter(
    "forward_only",
    [],  # No conditions - apply to all messages
    [("redirect", "destination@example.com")]
)

# OR: Add redirect with copy (keep local + forward)
# For Zimbra accounts with zimbraPrefMailLocalDeliveryDisabled=FALSE
# Requires adding the 'copy' extension
fs.require("copy")
fs.addfilter(
    "forward_with_copy",
    [],  # No conditions - apply to all messages
    [("redirect", ":copy", "destination@example.com")]
)

# Generate valid Sieve script
sieve_script = fs.tosieve()
```

### Pattern 3: Handling Multiple Forwarding Addresses

**What:** Create Sieve script that forwards to multiple destinations
**When to use:** When Zimbra account has multiple `zimbraMailForwardingAddress` entries

```python
# Zimbra can have multiple forwarding addresses
forwarding_addresses = ["dest1@example.com", "dest2@example.com"]
local_delivery_disabled = True

fs = FiltersSet("forwarders")

# Add redirect action for each destination
actions = []
for addr in forwarding_addresses:
    if local_delivery_disabled:
        actions.append(("redirect", addr))
    else:
        fs.require("copy")
        actions.append(("redirect", ":copy", addr))

fs.addfilter("forward_all", [], actions)
sieve_script = fs.tosieve()
```

**Example Output (Forward-Only):**

```sieve
require ["fileinto"];

# Rule: forward_only
redirect "destination@example.com";
```

**Example Output (Copy-Forward):**

```sieve
require ["fileinto","copy"];

# Rule: forward_with_copy
redirect :copy "destination@example.com";
```

**Example Output (Multiple Destinations):**

```sieve
require ["fileinto","copy"];

# Rule: forward_all
redirect :copy "dest1@example.com";
redirect :copy "dest2@example.com";
```

---

## Temporary Password Authentication Approach

### Pattern 4: Per-User Script Upload with Temporary Password

**Challenge:** ManageSieve requires user's plaintext password, but Mailcow stores password hashes.

**Solution:** Use temporary password approach for secure migration:

```python
def upload_sieve_for_user(email, sieve_script, mailcow_api, mailcow_host):
    """
    Upload Sieve script using temporary password for authentication.

    This approach:
    1. Generates temporary password
    2. Stores current password hash
    3. Sets temporary password via API
    4. Uploads Sieve script via ManageSieve
    5. Restores original password hash
    """
    import secrets

    # 1. Generate temporary password
    temp_password = secrets.token_urlsafe(32)

    # 2. Store current password hash
    current_hash = mailcow_api.get_mailbox(email)['password_hash']

    # 3. Set temporary password via API
    mailcow_api.update_mailbox(email, {'password': temp_password})

    try:
        # 4. Upload Sieve script via ManageSieve
        client = MANAGESIEVE(host=mailcow_host, port=4190)
        client.connect()
        client.login(email, temp_password)
        client.putscript("forwarders", sieve_script)
        client.setactive("forwarders")
        client.logout()

    finally:
        # 5. Restore original password hash (always executed)
        mailcow_api.update_mailbox(email, {'password_hash': current_hash})
```

**Why this approach:**
- Minimizes plaintext password exposure
- Restores original hash immediately after upload
- Works without requiring Dovecot master password configuration
- Safe even if ManageSieve upload fails (finally block ensures restoration)

**Alternative Approaches:**
1. **Dovecot Master User:** If configured, use master user authentication (e.g., `user@domain*master_user`)
2. **Master Password:** If Mailcow has master password configured, use that instead of temporary passwords

---

## Zimbra Forwarder Extraction

The forwarder extraction from Zimbra is **already implemented** in `migrator/sync/account_sync.py`:

```python
def _check_mail_forwarding(self, email: str, zimbra_details: Dict[str, Any]) -> None:
    """
    Check for and log mail forwarding rules from Zimbra.
    Already implemented - extracts forwarding data.
    """
    # Extract forwarding addresses
    forwarding_addresses = zimbra_details.get('zimbraMailForwardingAddress', [])

    # Ensure it's a list
    if not isinstance(forwarding_addresses, list):
        forwarding_addresses = [forwarding_addresses] if forwarding_addresses else []

    # Check if local delivery is disabled (forwarding-only)
    local_delivery = zimbra_details.get('zimbraPrefMailLocalDeliveryDisabled', 'FALSE')
    is_forward_only = local_delivery.upper() == 'TRUE'

    # This data is already being logged and stored
    # Phase 3-4 will use it to create Sieve filters
```

**Data Available:**
- `zimbraMailForwardingAddress`: List of destination email addresses
- `zimbraPrefMailLocalDeliveryDisabled`: Boolean flag (TRUE = forward-only, FALSE/missing = copy-forward)

---

## Complete Workflow Example

```python
from managesieve import MANAGESIEVE
from sievelib.factory import FiltersSet

def migrate_forwarders(email, forwarding_addresses, local_delivery_disabled,
                       mailcow_host, temp_password):
    """
    Migrate Zimbra forwarders to Mailcow Sieve filters.

    Args:
        email: User's email address
        forwarding_addresses: List of destination addresses
        local_delivery_disabled: Boolean, True if forwarding-only
        mailcow_host: Mailcow server hostname
        temp_password: Temporary password for ManageSieve auth
    """
    # Generate Sieve script
    fs = FiltersSet("forwarders")

    actions = []
    for dest_addr in forwarding_addresses:
        if local_delivery_disabled:
            # Forward-only: no local copy
            actions.append(("redirect", dest_addr))
        else:
            # Copy-forward: keep local copy
            fs.require("copy")
            actions.append(("redirect", ":copy", dest_addr))

    # Add filter rule
    fs.addfilter("forward_all", [], actions)
    sieve_script = fs.tosieve()

    # Upload to Mailcow via ManageSieve
    client = MANAGESIEVE(host=mailcow_host, port=4190)
    try:
        client.connect()
        client.login(email, temp_password)

        # Upload and activate script
        client.putscript("forwarders", sieve_script)
        client.setactive("forwarders")

        return True
    finally:
        client.logout()
```

---

## Key Pitfalls to Avoid

### 1. Assuming Mailcow REST API Exists for Sieve
**What goes wrong:** Attempting to create forwarders via Mailcow's REST API endpoints
**How to avoid:** Use ManageSieve protocol (port 4190) exclusively for Sieve filter management
**Warning signs:** API documentation doesn't mention Sieve endpoints

### 2. Forgetting to Activate Script After Upload
**What goes wrong:** Script is uploaded but not taking effect, emails aren't being forwarded
**How to avoid:** Always call `client.setactive("forwarders")` after `putscript()`
**Warning signs:** No errors but forwarding doesn't work; checking user's Sieve shows inactive script

### 3. Missing 'copy' Extension for Local Delivery
**What goes wrong:** Sieve script fails to parse or redirect doesn't keep local copy
**How to avoid:** Call `fs.require("copy")` before using `redirect :copy`
**Warning signs:** Sieve parse errors mentioning "unknown tag :copy"

### 4. Password Management for ManageSieve Authentication
**What goes wrong:** Cannot authenticate to ManageSieve because passwords are hashed, not plaintext
**How to avoid:** Use temporary password approach (Pattern 4) or configure Dovecot master password
**Warning signs:** Authentication failures despite correct credentials in Mailcow API

### 5. Not Distinguishing Forward-Only vs Copy-Forward
**What goes wrong:** Forwarded emails are kept locally when they shouldn't be, or vice versa
**How to avoid:** Check `zimbraPrefMailLocalDeliveryDisabled`; if TRUE, use `redirect`, if FALSE/missing, use `redirect :copy`
**Warning signs:** Users complain about duplicate emails or missing emails in local mailbox

### 6. TLS Certificate Validation Failures
**What goes wrong:** ManageSieve connection fails with certificate errors
**How to avoid:** Configure `managesieve` client with appropriate TLS settings; verify hostname matches certificate
**Warning signs:** SSL/TLS handshake errors, certificate verification failures

### 7. Hand-Rolling Sieve Syntax
**What goes wrong:** Invalid Sieve scripts due to missing `require` statements, improper escaping, syntax errors
**How to avoid:** Always use `sievelib.factory.FiltersSet` for script generation
**Warning signs:** Manual string concatenation with f-strings, hardcoded Sieve syntax

### 8. Skipping Script Activation
**What goes wrong:** Multiple scripts uploaded but none are active
**How to avoid:** Only one script can be active at a time; call `setactive()` to enable the script
**Warning signs:** `listscripts()` shows scripts but none marked as active

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Sieve syntax generation | String concatenation with f-strings | `sievelib.factory.FiltersSet` | Handles `require` statements, escaping, validation automatically |
| ManageSieve protocol | Raw socket communication | `managesieve` library | RFC 5804 implementation with proper authentication and TLS |
| Sieve script validation | Manual parsing | `sievelib` parser | Detects syntax errors before upload |
| Password management | Store plaintext passwords | Temporary password approach | Security: minimize plaintext password exposure |
| Connection pooling | Custom connection manager | Standard context managers | ManageSieve connections are lightweight, create per-operation |

---

## Libraries Used

### managesieve (0.8.1+)
- **Purpose:** ManageSieve protocol client (RFC 5804)
- **Why Standard:** Pure Python implementation, supports Python 3.6-3.13
- **Installation:** `pip install managesieve>=0.8.1`

### sievelib (1.4+)
- **Purpose:** Sieve script generation and parsing
- **Why Standard:** High-level API for programmatic Sieve syntax generation, handles parsing and validation
- **Installation:** `pip install sievelib>=1.4`

---

## Open Questions for Implementation

1. **Mailcow Master Password Configuration**
   - Need to research whether Mailcow has Dovecot master password configured by default
   - If yes, can use master user authentication instead of temporary password approach
   - Action: Check during Phase 3 implementation

2. **Existing Sieve Filters Preservation**
   - Users might have existing Sieve filters in Mailcow
   - Decision needed: Merge with existing filters or overwrite?
   - Action: Check if script "forwarders" exists; if yes, consider merge strategy

3. **Error Handling for Partial Failures**
   - Some users might have complex existing Sieve scripts that conflict
   - Need strategy for handling ManageSieve upload failures
   - Action: Log failures to state database, provide report of accounts needing manual review

---

## References

### Primary Sources
- [Mailcow Community: SIEVE create filter with API or CLI](https://community.mailcow.email/d/5595-sieve-create-filter-with-api-or-cli) - Confirms no REST API (Nov 2025)
- [managesieve Documentation](https://managesieve.readthedocs.io/en/stable/) - Official library docs
- [managesieve PyPI](https://pypi.org/project/managesieve/) - Library version and installation
- [sievelib GitHub](https://github.com/tonioo/sievelib) - Sieve script generation library
- [Mailcow Dovecot Configuration](https://github.com/mailcow/mailcow-dockerized/blob/master/data/conf/dovecot/dovecot.conf) - ManageSieve port 4190 confirmed
- [Zimbra Wiki: Obtain all forwards per account](https://wiki.zimbra.com/wiki/Obtain_all_the_forwards_per_each_account) - Zimbra extraction

### RFC Standards
- RFC 5804: ManageSieve protocol specification
- RFC 5228: Sieve email filtering language

---

**Status:** Ready for Phase 3 implementation
**Next Steps:** Implement `MailcowDestination` adapter methods for forwarder sync in Phase 3
