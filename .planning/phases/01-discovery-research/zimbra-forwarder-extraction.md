# Zimbra Mail Forwarder Extraction

This document describes how mail forwarding rules are extracted from Zimbra and the data structure available for Phase 2 implementation.

## Overview

Zimbra mail forwarding is already extracted via the `_check_mail_forwarding` method in `migrator/sync/account_sync.py` (line 429). This method is called during account synchronization after successful account creation.

## Zimbra Attributes

### Primary Attributes

1. **`zimbraMailForwardingAddress`**
   - Type: Multi-value attribute (list of strings)
   - Contains: External email addresses to forward mail to
   - Format: Standard email addresses (e.g., `external@example.com`)
   - Can contain multiple forwarding addresses
   - Always returned as a list by `_parse_zmprov_output` (see zimbra.py line 435)

2. **`zimbraPrefMailLocalDeliveryDisabled`**
   - Type: Boolean attribute (stored as string "TRUE" or "FALSE")
   - Indicates forwarding behavior:
     - `TRUE`: Forward-only (no local copy kept in mailbox)
     - `FALSE`: Copy forwarding (mail delivered locally AND forwarded)
   - Default: `FALSE` if not present

3. **`zimbraPrefMailForwardingAddress`** (optional)
   - Type: String
   - User preference setting for forwarding address
   - May differ from admin-set `zimbraMailForwardingAddress`
   - Logged for informational purposes only

## Data Extraction Flow

### 1. Source Data Collection (zimbra.py)

**Command:** `zmprov ga <email>`

The `get_account_details` method (zimbra.py line 176) executes:
```bash
/opt/zimbra/bin/zmprov ga user@example.com
```

**Output format:**
```
# name user@example.com
zimbraMailForwardingAddress: external1@example.com
zimbraMailForwardingAddress: external2@example.com
zimbraPrefMailLocalDeliveryDisabled: TRUE
zimbraPrefMailForwardingAddress: external1@example.com
displayName: User Name
...
```

**Parsing:** The `_parse_zmprov_output` method (zimbra.py line 362) converts this to a dictionary:
```python
{
    'zimbraMailForwardingAddress': ['external1@example.com', 'external2@example.com'],
    'zimbraPrefMailLocalDeliveryDisabled': 'TRUE',
    'zimbraPrefMailForwardingAddress': 'external1@example.com',
    'displayName': 'User Name',
    ...
}
```

### 2. Forwarding Detection (account_sync.py)

The `_check_mail_forwarding` method (line 429) processes the extracted data:

1. **Extract forwarding addresses** from `zimbraMailForwardingAddress`
2. **Normalize to list** (handles single value or multi-value)
3. **Filter** out empty values and self-references
4. **Check delivery mode** via `zimbraPrefMailLocalDeliveryDisabled`
5. **Log warnings** for manual setup requirements
6. **Store in database** for reporting

### 3. Data Storage

Forwarding information is stored in the SQLite database `accounts` table:

**Field:** `zimbra_data` (JSON column)

**Structure:**
```json
{
    "mail_forwarding": {
        "addresses": ["external1@example.com", "external2@example.com"],
        "local_delivery_disabled": true,
        "user_preference": "external1@example.com"
    }
}
```

Additionally, a log entry is created in the `error_log` table with:
- `error_type`: `'forwarding_required'`
- `entity_id`: Account email address
- `message`: Summary of forwarding rules

## Example Data Structures

### Example 1: Single Forward-Only Address

**Zimbra attributes:**
```python
{
    'zimbraMailForwardingAddress': ['boss@company.com'],
    'zimbraPrefMailLocalDeliveryDisabled': 'TRUE'
}
```

**Stored in database:**
```json
{
    "mail_forwarding": {
        "addresses": ["boss@company.com"],
        "local_delivery_disabled": true,
        "user_preference": null
    }
}
```

**Behavior:** All mail forwarded to boss@company.com, no local copy kept.

### Example 2: Multiple Addresses with Local Copy

**Zimbra attributes:**
```python
{
    'zimbraMailForwardingAddress': ['home@personal.com', 'mobile@phone.com'],
    'zimbraPrefMailLocalDeliveryDisabled': 'FALSE'
}
```

**Stored in database:**
```json
{
    "mail_forwarding": {
        "addresses": ["home@personal.com", "mobile@phone.com"],
        "local_delivery_disabled": false,
        "user_preference": null
    }
}
```

**Behavior:** Mail delivered to local mailbox AND forwarded to both addresses.

### Example 3: No Forwarding

**Zimbra attributes:**
```python
{
    'zimbraMailForwardingAddress': []
}
```

**No forwarding data stored** - `_check_mail_forwarding` returns early (line 451).

## Code References

### Key Files and Methods

1. **migrator/sources/zimbra.py**
   - `get_account_details(email)` (line 176): Executes `zmprov ga` command
   - `_parse_zmprov_output(output)` (line 362): Parses zmprov output
   - `_add_attribute(attributes, key, values)` (line 417): Normalizes multi-value attributes

2. **migrator/sync/account_sync.py**
   - `sync_account(account_state)` (line 107): Main account sync orchestration
   - `_check_mail_forwarding(email, zimbra_details)` (line 429): Forwarding detection and logging

### Multi-Value Attribute Handling

Zimbra.py line 435-437 ensures forwarding addresses are always returned as lists:
```python
multi_value_attrs = ['zimbraMailAlias', 'zimbraMailForwardingAddress', 'zimbraDomainName']
if key in multi_value_attrs and not isinstance(attributes[key], list):
    attributes[key] = [attributes[key]] if attributes[key] else []
```

## Current Behavior

As of this documentation:
- Forwarding rules are **detected and logged** during account migration
- Forwarding data is **stored in the database** for reporting
- Forwarding rules are **NOT automatically created** in Mailcow
- Users/admins must **manually configure** forwarding in Mailcow after migration

## Notes for Phase 2 Implementation

When implementing Mailcow forwarder creation in Phase 2:

1. **Data is already available** - No changes needed to Zimbra extraction
2. **Access forwarding data** via `StateManager.get_account(email)` and parse `zimbra_data` JSON
3. **Handle both modes:**
   - Forward-only: Use ManageSieve to create redirect rule (discard local copy)
   - Copy forwarding: Use ManageSieve to create redirect rule with `keep` flag
4. **Support multiple addresses** - Zimbra allows forwarding to multiple recipients
5. **Error handling** - Some accounts may have invalid or unreachable forwarding addresses
6. **Testing** - Verify both forward-only and copy-forwarding behaviors

## Verification Commands

To manually verify forwarding settings in Zimbra:
```bash
# Get account details including forwarding
zmprov ga user@example.com | grep -i forward

# Get specific forwarding attributes
zmprov ga user@example.com zimbraMailForwardingAddress zimbraPrefMailLocalDeliveryDisabled
```

To query forwarding data from migration database:
```sql
-- Get all accounts with forwarding rules
SELECT email, zimbra_data
FROM accounts
WHERE zimbra_data LIKE '%mail_forwarding%';

-- Get forwarding error log entries
SELECT *
FROM error_log
WHERE error_type = 'forwarding_required';
```
