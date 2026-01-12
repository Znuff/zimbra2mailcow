# Testing Guide: Zimbra to Mailcow Migration Tool

## Prerequisites

Before testing, ensure:
1. Python dependencies are installed: `pip install -r requirements.txt`
2. Database is initialized: `python -m migrator --init-db --config config.yaml`
3. Config file is set up with valid Zimbra and Mailcow credentials

## Test Scenarios

### 1. Test Basic Infrastructure

#### Test Database Initialization
```bash
python -m migrator --init-db
```
**Expected:** Database created at configured path with all tables

#### Test Connections
```bash
python -m migrator --config config.yaml --test-zimbra
python -m migrator --config config.yaml --test-mailcow
```
**Expected:** Both connections pass, showing server details

#### Check Status
```bash
python -m migrator --status --config config.yaml
```
**Expected:** Shows migration statistics (should be empty initially)

---

### 2. Test Account Filtering (NEW)

#### Single Account Migration
```bash
# Create just one account
python -m migrator --config config.yaml --accounts-only --account test@example.com --dry-run
```
**Expected:**
- Logs show filtering to single account
- Only test@example.com is processed
- Other accounts skipped

#### Multiple Accounts from File
```bash
# Create test file
echo "user1@example.com" > test_accounts.txt
echo "user2@example.com" >> test_accounts.txt
echo "user3@example.com" >> test_accounts.txt

# Migrate only these accounts
python -m migrator --config config.yaml --accounts-only --accounts-from-file test_accounts.txt --dry-run
```
**Expected:**
- Logs show "Loaded 3 accounts from test_accounts.txt"
- Only accounts from file are processed
- Other accounts skipped

#### Domain Filtering
```bash
python -m migrator --config config.yaml --domain example.com --dry-run
```
**Expected:**
- Only domain example.com is migrated
- Accounts from this domain are created
- Other domains skipped

---

### 3. Test Mail Sync Filtering (NEW)

#### Mail-Only Mode
```bash
# Sync mail for all accounts needing sync
python -m migrator --config config.yaml --mail-only --dry-run
```
**Expected:**
- Skips domain and account creation phases
- Processes mail sync for accounts in "created" status
- Shows imapsync commands (with passwords hidden)

#### Mail Sync for Specific Account
```bash
python -m migrator --config config.yaml --mail-only --account user@example.com --dry-run
```
**Expected:**
- Only syncs mail for user@example.com
- Other accounts skipped
- Logs show filter applied

#### Override Message Threshold
```bash
# Lower threshold to 50k messages
python -m migrator --config config.yaml --mail-only --mail-sync-threshold 50000 --dry-run
```
**Expected:**
- Logs show "Overriding mail sync threshold to 50000"
- Accounts with >50k messages are skipped
- Smaller mailboxes are synced

#### Disable Threshold
```bash
# Sync all mailboxes regardless of size
python -m migrator --config config.yaml --mail-only --mail-sync-threshold 0 --dry-run
```
**Expected:**
- No threshold filtering applied
- All accounts are synced

---

### 4. Test Pipeline Mode (NEW)

#### Pipeline Mode vs Standard Mode
```bash
# Standard mode (sequential)
python -m migrator --config config.yaml --dry-run

# Pipeline mode (parallel)
python -m migrator --config config.yaml --pipeline-mode --dry-run
```
**Expected for pipeline mode:**
- Logs show "Running full migration workflow with pipeline mode"
- Logs show "Pipeline mode enabled - will sync mail as accounts are created"
- Accounts are created and immediately queued for mail sync
- Mail sync starts before all accounts are done
- Logs show "Pipeline mail sync completed: X synced, Y failed"
- No separate "PHASE 4: MAIL SYNCHRONIZATION" section

---

### 5. Test Combined Scenarios

#### Filtered Pipeline Mode
```bash
# Pipeline mode with account filtering
echo "urgent@example.com" > urgent.txt
echo "priority@example.com" >> urgent.txt

python -m migrator --config config.yaml --pipeline-mode --accounts-from-file urgent.txt --dry-run
```
**Expected:**
- Only accounts from file are processed
- Pipeline mode still active
- Mail sync starts as accounts are created

#### Mail-Only with Threshold and Account Filter
```bash
python -m migrator --config config.yaml --mail-only \
  --account user@example.com \
  --mail-sync-threshold 10000 \
  --dry-run
```
**Expected:**
- Only user@example.com is processed
- Skipped if it has >10k messages
- Synced if it has <=10k messages

---

### 6. Test Error Handling

#### Invalid Account
```bash
python -m migrator --config config.yaml --account nonexistent@example.com --dry-run
```
**Expected:**
- Migration runs without errors
- Account not found or skipped
- Proper error logging

#### Invalid File Path
```bash
python -m migrator --config config.yaml --accounts-from-file /nonexistent/file.txt
```
**Expected:**
- Error message: "Failed to load accounts from file"
- Script exits gracefully
- No partial processing

#### Missing Config
```bash
python -m migrator --config nonexistent.yaml
```
**Expected:**
- Configuration error message
- Script exits with error code
- No changes made

---

### 7. Test Full Migration Workflows

#### Complete Migration (Standard)
```bash
python -m migrator --config config.yaml
```
**Expected:**
- PHASE 1: Discovery (domains and accounts)
- PHASE 2: Domain Synchronization
- PHASE 3: Account Synchronization
- PHASE 4: Mail Synchronization
- PHASE 5: Report Generation
- All phases complete successfully

#### Complete Migration (Pipeline)
```bash
python -m migrator --config config.yaml --pipeline-mode
```
**Expected:**
- PHASE 1: Discovery
- PHASE 2: Domain Synchronization
- PHASE 3: Account Synchronization (with pipeline)
- PHASE 4: Skipped (already done in pipeline)
- PHASE 5: Report Generation
- Faster than standard mode

#### Phased Migration
```bash
# Step 1: Domains only
python -m migrator --config config.yaml --domains-only

# Step 2: Accounts only
python -m migrator --config config.yaml --accounts-only

# Step 3: Mail only
python -m migrator --config config.yaml --mail-only
```
**Expected:**
- Each phase completes independently
- Status updates after each phase
- Can resume at any point

---

### 8. Verify Orchestrator Routing

#### Should Use Orchestrator
```bash
python -m migrator --config config.yaml
python -m migrator --config config.yaml --pipeline-mode
```
**Expected:** Logs show "Using MigrationOrchestrator for full migration"

#### Should Use Manual Mode
```bash
python -m migrator --config config.yaml --account user@example.com
python -m migrator --config config.yaml --accounts-from-file accounts.txt
python -m migrator --config config.yaml --domains-only
python -m migrator --config config.yaml --accounts-only
python -m migrator --config config.yaml --mail-only
```
**Expected:** Logs show individual component usage (not orchestrator)

---

## Validation Checklist

After running tests, verify:

### CLI Arguments Work
- [ ] `--account <email>` filters to single account
- [ ] `--accounts-from-file <path>` loads accounts from file
- [ ] `--mail-sync-threshold <N>` overrides config threshold
- [ ] `--pipeline-mode` enables parallel processing
- [ ] `--mail-only` skips domain/account phases

### Components Are Wired
- [ ] `MigrationOrchestrator` is used for full migrations
- [ ] `AccountSync` is used for `--accounts-only`
- [ ] `MailSync` is used for `--mail-only`
- [ ] All components receive proper filters

### Filtering Works
- [ ] Include filters work (account, domain)
- [ ] Exclude filters still work (from config)
- [ ] File-based account loading works
- [ ] Message threshold filtering works

### Pipeline Mode Works
- [ ] Accounts and mail sync run in parallel
- [ ] No separate mail sync phase
- [ ] Logs show pipeline activity
- [ ] Performance improvement visible

### Error Handling
- [ ] Invalid inputs show clear errors
- [ ] Missing files handled gracefully
- [ ] Failed accounts don't stop migration
- [ ] All errors logged to database

### Help and Documentation
- [ ] `--help` shows all new arguments
- [ ] Examples in help are accurate
- [ ] Config comments are clear

---

## Performance Testing

### Measure Standard vs Pipeline Mode

```bash
# Create test accounts file with 10-20 accounts
# ... create test_accounts.txt ...

# Test standard mode
time python -m migrator --config config.yaml --accounts-from-file test_accounts.txt

# Test pipeline mode
time python -m migrator --config config.yaml --accounts-from-file test_accounts.txt --pipeline-mode
```

**Expected:** Pipeline mode should be faster, especially with many accounts

---

## Common Issues and Solutions

### Issue: "Account migration not yet implemented"
**Cause:** Old code still in place
**Solution:** Verify cli.py lines 674-696 contain new AccountSync code

### Issue: "--account flag not recognized"
**Cause:** CLI arguments not added
**Solution:** Check cli.py lines 166-188 for new arguments

### Issue: Pipeline mode doesn't work
**Cause:** Orchestrator not updated
**Solution:** Check orchestrator.py has `pipeline_mode` parameter and `_sync_accounts_with_pipeline()` method

### Issue: Filters not applied
**Cause:** Filter building logic missing
**Solution:** Check cli.py lines 585-604 for filter building code

---

## Regression Testing

Ensure existing functionality still works:

- [ ] `--domains-only` works
- [ ] `--accounts-only` works
- [ ] `--dry-run` works
- [ ] `--status` works
- [ ] `--resume` works
- [ ] Config file filters still apply
- [ ] Existing migrations continue from previous state

---

## Success Criteria

All tests pass when:
1. All CLI arguments are recognized
2. All filter types work correctly
3. Pipeline mode shows performance improvement
4. Mail-only mode syncs mail successfully
5. No regressions in existing functionality
6. Error handling is graceful
7. Logging is informative
8. Documentation is clear
