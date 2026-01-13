# Phase 1: Discovery & Research - Context

**Gathered:** 2026-01-13
**Status:** Ready for research

<vision>
## How This Should Work

This is a documentation-focused research phase. The Zimbra side is already handled - we're extracting forwarders from the Zimbra user API and currently just printing them at the end of migration.

The research needs to focus on the Mailcow side. Specifically, understanding that Mailcow uses Sieve filters for forwarders (not a simple forwarder API). This phase is about discovering how to work with Mailcow's Sieve implementation - reading the official documentation and API specs to understand the structure.

The outcome should be a clear understanding of how to create Sieve filters via Mailcow's API, so we can translate the Zimbra forwarders we're already extracting into equivalent Sieve filter rules.

</vision>

<essential>
## What Must Be Nailed

- **Finding the Mailcow Sieve API** - This is the critical piece. We need to discover how to create and update Sieve filters via Mailcow's API. What endpoints exist? What's the payload format? How does authentication work?

</essential>

<boundaries>
## What's Out of Scope

- **No complex Sieve features** - Only focus on simple forwarding rules. We're not building a full Sieve filter migration system, just handling basic email forwarding
- **No Zimbra extraction changes** - The Zimbra side already works. We're extracting forwarders from the API, don't modify that
- **No implementation yet** - This is pure research and discovery. Implementation comes in later phases

</boundaries>

<specifics>
## Specific Ideas

No specific requirements - open to standard approaches

</specifics>

<notes>
## Additional Context

**Current state:**
- Already extracting forwarders from Zimbra user API
- Currently only printing forwarder data at end of migration
- Not yet creating anything in Mailcow

**Key discovery:**
- Mailcow only supports Sieve filters for forwarders (no simple forwarder endpoint)
- This means we need to generate Sieve filter syntax, not just simple API calls

**Research priority:**
- Primary: Mailcow Sieve API (how to create filters programmatically)
- Secondary: Basic Sieve syntax for simple forwarding (input: email address, output: valid Sieve filter)
- Tertiary: Data transformation (Zimbra forwarder data → Sieve filter format)

</notes>

---

*Phase: 1-discovery-research*
*Context gathered: 2026-01-13*