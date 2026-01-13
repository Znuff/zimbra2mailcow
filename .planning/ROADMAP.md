# Roadmap: Zimbra to Mailcow Migration Tool

## Overview

Add forwarder migration capability to the existing Zimbra to Mailcow migration tool. This completes the feature coverage goal by automating the last major Zimbra email feature that currently requires manual migration. The implementation follows established adapter and sync patterns already proven with domains, accounts, aliases, and distribution lists.

## Domain Expertise

None

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Discovery & Research** - Understand Zimbra forwarder mechanisms and Mailcow forwarder API
- [ ] **Phase 2: Zimbra Forwarder Extraction** - Add forwarder retrieval to ZimbraSource adapter
- [ ] **Phase 3: Mailcow Forwarder Creation** - Add forwarder creation to MailcowDestination adapter
- [ ] **Phase 4: Forwarder Sync Module** - Implement ForwarderSync class and orchestrator integration
- [ ] **Phase 5: Testing & Documentation** - End-to-end testing, validation, and user documentation

## Phase Details

### Phase 1: Discovery & Research
**Goal**: Understand Zimbra forwarder data structures and Mailcow API for creating forwarders
**Depends on**: Nothing (first phase)
**Research**: Likely (external systems and APIs)
**Research topics**: Zimbra forwarder data structure from zmprov commands, Mailcow forwarder/alias API endpoints and authentication, field mapping between systems
**Plans**: 2-3 plans

Plans:
- [x] 01-01: Research Zimbra forwarder extraction via zmprov
- [x] 01-02: Research Mailcow forwarder API endpoints and payload format

### Phase 2: Zimbra Forwarder Extraction
**Goal**: Add methods to ZimbraSource adapter to extract forwarder configurations
**Depends on**: Phase 1
**Research**: Unlikely (follows existing ZimbraSource adapter patterns)
**Plans**: 2 plans

Plans:
- [ ] 02-01: Implement get_forwarders() method in ZimbraSource
- [ ] 02-02: Add forwarder data validation and transformation

### Phase 3: Mailcow Forwarder Creation
**Goal**: Add methods to MailcowDestination adapter to create forwarders via API
**Depends on**: Phase 1
**Research**: Likely (Mailcow API integration)
**Research topics**: Mailcow API endpoints for forwarder creation, authentication headers, request/response format, error handling
**Plans**: 2 plans

Plans:
- [ ] 03-01: Implement create_forwarder() method in MailcowDestination
- [ ] 03-02: Add forwarder API error handling and validation

### Phase 4: Forwarder Sync Module
**Goal**: Create ForwarderSync class and integrate with orchestrator
**Depends on**: Phase 2, Phase 3
**Research**: Unlikely (follows existing sync module patterns from DomainSync, AccountSync, etc.)
**Plans**: 3 plans

Plans:
- [ ] 04-01: Implement ForwarderSync class with sync logic
- [ ] 04-02: Add forwarder state tracking to StateManager
- [ ] 04-03: Integrate ForwarderSync into MigrationOrchestrator

### Phase 5: Testing & Documentation
**Goal**: Validate end-to-end forwarder migration and update user documentation
**Depends on**: Phase 4
**Research**: Unlikely (standard testing and documentation practices)
**Plans**: 2 plans

Plans:
- [ ] 05-01: Test forwarder migration end-to-end
- [ ] 05-02: Update README and configuration examples

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Discovery & Research | 2/2 | Complete | 2026-01-13 |
| 2. Zimbra Forwarder Extraction | 0/2 | Not started | - |
| 3. Mailcow Forwarder Creation | 0/2 | Not started | - |
| 4. Forwarder Sync Module | 0/3 | Not started | - |
| 5. Testing & Documentation | 0/2 | Not started | - |
