# Zimbra to Mailcow Migration Tool

## What This Is

A Python CLI tool that automates complete email server migrations from Zimbra to Mailcow. Extracts domains, accounts, mailbox content, aliases, distribution lists, and mail forwarding rules from Zimbra via SSH and recreates them in Mailcow via API, with persistent state tracking for resume capability.

## Core Value

Complete feature coverage - if it exists in Zimbra and has an equivalent in Mailcow, this tool migrates it automatically. No manual intervention, no data left behind.

## Requirements

### Validated

<!-- Shipped and confirmed in existing codebase -->

- ✓ Domain migration - Zimbra domains → Mailcow domains — existing
- ✓ Account migration - Zimbra accounts → Mailcow mailboxes with password hash preservation — existing
- ✓ Mailbox content sync - IMAP-to-IMAP mail transfer via imapsync — existing
- ✓ Alias migration - Zimbra aliases → Mailcow aliases — existing
- ✓ Distribution list migration - Zimbra distribution lists → Mailcow alias forwarding — existing
- ✓ State persistence - SQLite tracking for resumable migrations — existing
- ✓ Error handling - Retry logic, progress tracking, detailed logging — existing

### Active

<!-- Current scope - building toward these -->

- [ ] Forwarder migration - Detect and migrate all Zimbra mail forwarding rules to Mailcow automatically

### Out of Scope

<!-- Explicit boundaries -->

- Other source/destination systems — Tool is specifically for Zimbra→Mailcow only, not a general-purpose migration framework
- Advanced Zimbra features — Skip Briefcase, Tasks, Calendar (beyond basic email), Zimlets, and other Zimbra-specific extensions that have no Mailcow equivalent
- Rollback/reverse migration — One-way migration only, no support for migrating back from Mailcow to Zimbra
- Real-time sync — One-time migration tool, not a continuous synchronization system

## Context

This tool addresses the gap in automated Zimbra-to-Mailcow migrations. Existing manual processes are error-prone and time-consuming for organizations with many users and complex mail configurations.

**Technical environment:**
- Python 3.8+ CLI application
- SSH access to Zimbra server (uses `zmprov` commands for data extraction)
- Mailcow Dockerized REST API for destination operations
- External dependency: imapsync for mail content transfer
- SQLite for local state management

**Current state:**
- Core migration phases implemented and working
- Architecture uses adapter pattern for source/destination abstraction
- Orchestrator coordinates multi-phase workflow
- Forwarders are the last major Zimbra feature not yet automated

**Known patterns:**
- Each migration entity (domains, accounts, etc.) has dedicated sync module in `migrator/sync/`
- Source adapters in `migrator/sources/` extract from Zimbra
- Destination adapters in `migrator/destinations/` create in Mailcow
- State manager tracks progress for resume capability

## Constraints

- **External tool dependency**: imapsync must be installed on system — Required for mail content synchronization, not manageable via Python package
- **Network access**: Direct network connectivity required to both Zimbra (SSH + IMAP) and Mailcow (HTTPS API + IMAP) — Migration server must reach both systems
- **Zimbra version**: Assumes Zimbra 8.x command structure — `zmprov` command interface must be available

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python CLI vs web service | Simpler deployment, one-time migration use case doesn't justify web UI overhead | ✓ Good |
| Adapter pattern for source/destination | Allows potential future expansion to other mail systems without core refactoring | — Pending |
| SQLite for state | Lightweight, no external database dependency, sufficient for local state tracking | ✓ Good |
| External imapsync vs custom IMAP | imapsync is battle-tested and handles edge cases better than custom implementation | ✓ Good |

---
*Last updated: 2026-01-13 after initialization*
