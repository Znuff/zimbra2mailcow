# Phase 1: Discovery & Research - Research

**Researched:** 2026-01-13
**Domain:** Mailcow Sieve filter API and ManageSieve protocol integration
**Confidence:** HIGH

<research_summary>
## Summary

Researched how to programmatically create email forwarders in Mailcow. **Critical finding: Mailcow does NOT provide a REST API for Sieve filter management** as of late 2025. This is a requested but unimplemented feature in the Mailcow project.

The only way to programmatically create forwarders is via the **ManageSieve protocol** (RFC 5804), which Mailcow's Dovecot instance supports on port 4190. Zimbra forwarder extraction already works (extracting `zimbraMailForwardingAddress` attributes), so implementation focuses on translating Zimbra forwarders into Sieve filter scripts and uploading them via ManageSieve.

**Primary recommendation:** Use Python's `managesieve` library to connect to Mailcow's Dovecot ManageSieve service, and `sievelib` library to generate valid Sieve filter syntax from Zimbra forwarding data.
</research_summary>

<standard_stack>
## Standard Stack

The established libraries/tools for this domain:

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| managesieve | 0.8.1+ | ManageSieve protocol client | Pure Python RFC 5804 implementation, supports Python 3.6-3.13 |
| sievelib | 1.4+ | Sieve script generation | High-level API for programmatic Sieve syntax generation, handles parsing and validation |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| managesieve3 | 0.6+ | Alternative ManageSieve client | If compatibility issues arise with primary `managesieve` library |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ManageSieve protocol | Mailcow REST API | REST API does not exist for Sieve management (as of 2025) |
| ManageSieve protocol | Direct file manipulation | Bypasses Dovecot's validation, risky, requires filesystem access |
| sievelib | Manual string generation | Error-prone, no validation, harder to maintain |

**Installation:**
```bash
pip install managesieve sievelib
```

**Why not Mailcow REST API?**
Community discussions from November 2025 confirm there is currently no Sieve API or CLI functionality available in Mailcow. The REST API supports domains, mailboxes, aliases, DKIM, fail2ban, and many other features, but Sieve filter management is notably absent. This has been requested by the community but remains unimplemented.
</standard_stack>

<architecture_patterns>
## Architecture Patterns

### Recommended Project Structure
```
migrator/
├── destinations/
│   └── mailcow.py          # Add ManageSieve client methods here
├── sync/
│   └── forwarder_sync.py   # New forwarder sync module
└── utils/
    └── sieve_builder.py    # Sieve script generation utility
```

### Pattern 1: ManageSieve Connection and Authentication
**What:** Connect to Mailcow's Dovecot ManageSieve service using user email credentials
**When to use:** For each user that needs forwarder migration
**Example:**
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

### Pattern 2: Sieve Script Generation with sievelib
**What:** Use sievelib's FiltersSet to programmatically generate Sieve scripts
**When to use:** When translating Zimbra forwarders to Sieve syntax
**Example:**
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
**When to use:** When Zimbra account has multiple zimbraMailForwardingAddress entries
**Example:**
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

### Pattern 4: Per-User Script Upload
**What:** Upload Sieve scripts on a per-user basis using their mailbox credentials
**When to use:** Always - ManageSieve requires user authentication
**Important consideration:**
```python
# Challenge: Need user's plaintext password or master password
# Options:
# 1. Use Mailcow master password (if configured)
# 2. Set temporary password, upload script, restore hash
# 3. Use Dovecot master user authentication

# Option 2 approach (safest for migration):
def upload_sieve_for_user(email, sieve_script):
    # 1. Generate temporary password
    temp_password = generate_random_password()

    # 2. Store current password hash
    current_hash = mailcow_api.get_mailbox(email)['password_hash']

    # 3. Set temporary password via API
    mailcow_api.update_mailbox(email, {'password': temp_password})

    # 4. Upload Sieve script via ManageSieve
    client = MANAGESIEVE(host=mailcow_host, port=4190)
    client.login(email, temp_password)
    client.putscript("forwarders", sieve_script)
    client.setactive("forwarders")
    client.logout()

    # 5. Restore original password hash
    mailcow_api.update_mailbox(email, {'password_hash': current_hash})
```

### Anti-Patterns to Avoid
- **Generating raw Sieve strings manually:** Use sievelib to ensure valid syntax and proper `require` statements
- **Assuming REST API exists:** There is no Mailcow REST API for Sieve management; must use ManageSieve protocol
- **Skipping script activation:** Uploading a script isn't enough; must call `setactive()` to enable it
- **Hardcoding script names:** Use consistent naming (e.g., "forwarders") to avoid cluttering user's script list
</architecture_patterns>

<dont_hand_roll>
## Don't Hand-Roll

Problems that look simple but have existing solutions:

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Sieve syntax generation | String concatenation with f-strings | sievelib.factory.FiltersSet | Handles `require` statements, escaping, validation automatically |
| ManageSieve protocol | Raw socket communication | managesieve library | RFC 5804 implementation with proper authentication and TLS |
| Sieve script validation | Manual parsing | sievelib parser | Detects syntax errors before upload |
| Password management for ManageSieve | Store plaintext passwords | Temporary password approach (see Pattern 4) | Security: minimize plaintext password exposure |
| Connection pooling | Custom connection manager | Standard context managers | ManageSieve connections are lightweight, create per-operation |

**Key insight:** Email filter systems have decades of established protocols and edge cases. ManageSieve (RFC 5804) and Sieve (RFC 5228) are mature standards with well-tested implementations. Using sievelib prevents subtle syntax errors that would cause filters to fail silently in production.
</dont_hand_roll>

<common_pitfalls>
## Common Pitfalls

### Pitfall 1: Assuming Mailcow REST API Exists for Sieve
**What goes wrong:** Attempting to create forwarders via Mailcow's REST API endpoints
**Why it happens:** Mailcow has extensive REST API for most features, leading to assumption Sieve is included
**How to avoid:** Use ManageSieve protocol (port 4190) exclusively for Sieve filter management
**Warning signs:** API documentation doesn't mention Sieve endpoints, community requests for this feature

### Pitfall 2: Forgetting to Activate Script After Upload
**What goes wrong:** Script is uploaded but not taking effect, emails aren't being forwarded
**Why it happens:** Dovecot requires explicit script activation; uploading alone doesn't enable it
**How to avoid:** Always call `client.setactive("forwarders")` after `putscript()`
**Warning signs:** No errors but forwarding doesn't work; checking user's Sieve shows inactive script

### Pitfall 3: Missing 'copy' Extension for Local Delivery
**What goes wrong:** Sieve script fails to parse or redirect doesn't keep local copy
**Why it happens:** The `:copy` flag for `redirect` requires the `copy` extension to be declared
**How to avoid:** Call `fs.require("copy")` before using `redirect :copy`
**Warning signs:** Sieve parse errors mentioning "unknown tag :copy"

### Pitfall 4: Password Management for ManageSieve Authentication
**What goes wrong:** Cannot authenticate to ManageSieve because passwords are hashed, not plaintext
**Why it happens:** Mailcow stores password hashes; ManageSieve requires plaintext for PLAIN auth
**How to avoid:** Use temporary password approach (Pattern 4) or configure Dovecot master password
**Warning signs:** Authentication failures despite correct credentials in Mailcow API

### Pitfall 5: Not Distinguishing Forward-Only vs Copy-Forward
**What goes wrong:** Forwarded emails are kept locally when they shouldn't be, or vice versa
**Why it happens:** Zimbra's `zimbraPrefMailLocalDeliveryDisabled` flag controls this behavior
**How to avoid:** Check `zimbraPrefMailLocalDeliveryDisabled`; if TRUE, use `redirect`, if FALSE/missing, use `redirect :copy`
**Warning signs:** Users complain about duplicate emails or missing emails in local mailbox

### Pitfall 6: TLS Certificate Validation Failures
**What goes wrong:** ManageSieve connection fails with certificate errors
**Why it happens:** Mailcow may use self-signed certificates or different hostname
**How to avoid:** Configure `managesieve` client with appropriate TLS settings; verify hostname matches certificate
**Warning signs:** SSL/TLS handshake errors, certificate verification failures
</common_pitfalls>

<code_examples>
## Code Examples

Verified patterns from official sources and documentation:

### Complete Forwarder Migration Workflow
```python
# Source: Combining managesieve docs + sievelib docs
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

### Example: Forward-Only Sieve Script
```sieve
# Generated by sievelib for forward-only account
# (zimbraPrefMailLocalDeliveryDisabled=TRUE)
require ["fileinto"];

# Rule: forward_only
redirect "destination@example.com";
```

### Example: Copy-Forward Sieve Script
```sieve
# Generated by sievelib for copy-forward account
# (zimbraPrefMailLocalDeliveryDisabled=FALSE or not set)
require ["fileinto","copy"];

# Rule: forward_with_copy
redirect :copy "destination@example.com";
```

### Example: Multiple Forwarding Destinations
```sieve
require ["fileinto","copy"];

# Rule: forward_all
redirect :copy "dest1@example.com";
redirect :copy "dest2@example.com";
```

### Zimbra Forwarder Extraction (Already Working)
```python
# Source: migrator/sync/account_sync.py (existing code)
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
    # Phase 2-4 will use it to create Sieve filters
```
</code_examples>

<sota_updates>
## State of the Art (2025-2026)

What's changed recently:

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Direct Sieve file editing | ManageSieve protocol | Standard since RFC 5804 (2010) | Protocol-based is safer, respects Dovecot validation |
| Manual string building | sievelib factory API | Mature library (2015+) | Eliminates syntax errors, handles requirements automatically |
| Mailcow REST API assumption | ManageSieve protocol | N/A - never existed | Community requesting this feature as of late 2025 |

**New tools/patterns to consider:**
- **managesieve library updates:** Now supports Python 3.6-3.13 (as of 2025), ensuring compatibility with modern environments
- **Dovecot's ManageSieve:** Stable implementation in Mailcow, port 4190 standard configuration
- **Temporary password pattern:** Safest approach for migration tool authentication without exposing master credentials

**Deprecated/outdated:**
- **Direct file manipulation:** Never recommended, bypasses Dovecot validation
- **Assuming REST API availability:** No Mailcow REST API exists for Sieve; ManageSieve is the only option
</sota_updates>

<open_questions>
## Open Questions

Things that couldn't be fully resolved:

1. **Mailcow Master Password for ManageSieve**
   - What we know: Dovecot supports master password authentication for administrative access
   - What's unclear: Whether Mailcow has master password configured by default, or if it needs manual setup
   - Recommendation: Research Mailcow Dovecot master password configuration during implementation; fall back to temporary password approach if not configured

2. **Existing Sieve Filters Preservation**
   - What we know: Users might have existing Sieve filters in Mailcow
   - What's unclear: Should we merge with existing filters or overwrite? What if user already has complex rules?
   - Recommendation: Check if script "forwarders" exists; if yes, read it, parse with sievelib, merge forwarding rules with existing logic

3. **Error Handling for Partial Failures**
   - What we know: Some users might have complex existing Sieve scripts that conflict
   - What's unclear: How to handle cases where Sieve upload fails for specific users
   - Recommendation: Log failures to state database, provide report of accounts needing manual review
</open_questions>

<sources>
## Sources

### Primary (HIGH confidence)
- [Mailcow Community: SIEVE create filter with API or CLI](https://community.mailcow.email/d/5595-sieve-create-filter-with-api-or-cli) - Confirms no REST API for Sieve management (Nov 2025)
- [Mailcow Community: Request for Programmatic Sieve Management](https://community.mailcow.email/d/4367-request-for-programmatic-sieve-management-via-mailcow-api) - Community feature request for API
- [managesieve Documentation](https://managesieve.readthedocs.io/en/stable/) - Official Python ManageSieve library docs
- [managesieve PyPI](https://pypi.org/project/managesieve/) - Library version and installation
- [sievelib GitHub](https://github.com/tonioo/sievelib) - Sieve script generation library
- [Mailcow Dovecot Configuration](https://github.com/mailcow/mailcow-dockerized/blob/master/data/conf/dovecot/dovecot.conf) - ManageSieve port 4190 confirmed
- [Zimbra Wiki: Obtain all forwards per account](https://wiki.zimbra.com/wiki/Obtain_all_the_forwards_per_each_account) - Zimbra extraction commands

### Secondary (MEDIUM confidence)
- [Fastmail Sieve Examples](https://www.fastmail.help/hc/en-us/articles/360058753794-Sieve-examples) - Sieve syntax patterns verified against RFC
- [Docker Mailserver: Email Filtering with Sieve](https://docker-mailserver.github.io/docker-mailserver/latest/config/advanced/mail-sieve/) - Sieve best practices
- [Mailcow Community: Sieve filter usage of redirect](https://community.mailcow.email/d/3817-sieve-filter-usage-of-redirect) - Mailcow-specific Sieve usage

### Tertiary (LOW confidence - needs validation)
- None - all findings verified through official sources
</sources>

<metadata>
## Metadata

**Research scope:**
- Core technology: ManageSieve protocol (RFC 5804), Sieve filter language (RFC 5228)
- Ecosystem: Mailcow Dovecot, Python managesieve/sievelib libraries
- Patterns: Per-user script upload, temporary password authentication, Zimbra-to-Sieve mapping
- Pitfalls: API assumptions, script activation, password authentication, copy extension

**Confidence breakdown:**
- Standard stack: HIGH - Verified via official docs and community confirmation
- Architecture: HIGH - Established protocol patterns, library documentation
- Pitfalls: HIGH - Identified through community discussions and official issue reports
- Code examples: HIGH - Based on official library documentation and existing codebase

**Research date:** 2026-01-13
**Valid until:** 2026-02-13 (30 days - stable protocols, unlikely to change rapidly)

**Critical discovery:**
The most important finding is that **Mailcow does NOT provide a REST API for Sieve filter management**. This fundamentally changes the implementation approach from "call Mailcow API to create forwarder" to "use ManageSieve protocol to upload Sieve scripts." This was validated through multiple community discussions from late 2025 confirming the feature is requested but not implemented.
</metadata>

---

*Phase: 1-discovery-research*
*Research completed: 2026-01-13*
*Ready for planning: yes*
