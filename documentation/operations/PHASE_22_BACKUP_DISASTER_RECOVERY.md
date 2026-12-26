# Phase 22 — Database backup, restore, and disaster recovery

## Scope and safety

These scripts operate on the PostgreSQL Compose service (default service: db). They use the configured Compose database administrator role; the API runtime role is not granted backup/restore superuser privileges. Backups are sensitive financial/customer data and must never be committed to Git.

## Create a backup

    bash scripts/backup_database.sh

The script uses PostgreSQL custom format (pg_dump -Fc), writes to the ignored backups/ directory with directory mode 0700 and file mode 0600, and publishes a dump only after pg_dump succeeds. It writes a SHA-256 sidecar and JSON manifest containing UTC timestamp, database name, PostgreSQL version, database/backup sizes, backup filename, and checksum. No credentials are written. It does not automatically upload backups offsite.

### Optional encryption at rest

Install GnuPG on the operator host and place a strong passphrase in a protected file outside the repository. Restrict that file to the backup operator (for example mode 0600), then run:

    BACKUP_ENCRYPTION_PASSPHRASE_FILE=/secure/path/sao-backup-passphrase bash scripts/backup_database.sh

This produces an AES-256 GPG-encrypted dump. The checksum and manifest describe the encrypted artifact. Protect and separately back up the passphrase; loss of it makes encrypted backups unrecoverable. Do not pass the passphrase itself as a command-line argument or commit it.

## Verify a backup without touching the target database

    BACKUP_FILE=backups/sao_finance_YYYYMMDDTHHMMSSZ.dump bash scripts/verify_restore.sh

For encrypted files, also set BACKUP_ENCRYPTION_PASSPHRASE_FILE. The script checks the checksum, creates a uniquely named temporary database, restores into it with pg_restore --exit-on-error, verifies the Alembic revision and critical identity/ledger/settlement tables, then drops the temporary database on exit. It does not modify the application database.

Run this verification regularly and before relying on a backup for disaster recovery. A checksum proves file integrity against the sidecar, not that the database contents are logically correct; the isolated restore is the actual restore drill.

## Restore after an incident

Prefer restoring into a new/staging database and validating before switching application traffic. The destructive helper is intentionally guarded:

    CONFIRM_RESTORE=YES BACKUP_FILE=backups/sao_finance_YYYYMMDDTHHMMSSZ.dump bash scripts/restore_database.sh

For encrypted backup files, set the passphrase-file variable too. The helper validates the checksum and decrypts before invoking pg_restore. The target defaults to POSTGRES_DB (or sao_finance); set RESTORE_DATABASE to choose another existing database. This helper does not create a replacement database and should not be pointed at production without an approved incident runbook, tested rollback, and explicit operator authorization.

After a restore:
1. Keep customer traffic and financial write operations disabled until verification completes.
2. Confirm the Alembic revision and run the current application migration check.
3. Reconcile organization/branch/member counts against trusted operational records.
4. Reconcile ledger debit/credit totals by organization and currency; do not combine MMK and THB.
5. Reconcile provider attempts, settlement batches, and external provider statements. A database restore does not reverse transactions already processed by a provider.
6. Verify audit history, authentication/session behavior, readiness, and application logs.
7. Record the incident, selected backup timestamp, recovery point, operator, verification results, and any transactions requiring reconciliation.

The isolated restore check validates schema and core tables; it does not replace business-level reconciliation or provider-side settlement checks.

## Retention

Preview retention (default keeps the newest 14 checksum-verified backup sets):

    KEEP_COUNT=14 bash scripts/prune_backups.sh

Only apply after reviewing the dry run:

    KEEP_COUNT=14 bash scripts/prune_backups.sh --apply

Unverified or checksum-mismatched backups are preserved for manual investigation. Retention deletes only older verified backup sets and their sidecars/manifests. The script does not protect offsite copies; configure independent offsite retention and immutability with the chosen storage provider.

## Operational requirements still to configure

- Schedule backups using a production scheduler or managed database backup service; monitor success/failure and alert on missed runs.
- Copy encrypted backups to a separate account/region or other approved offsite location. Test retrieval credentials and restore from the offsite copy.
- Define and approve RPO/RTO based on business requirements; no numerical target is assumed by this project.
- Define retention, legal hold, privacy/data residency, encryption key rotation, and secure deletion requirements.
- Run periodic restore drills and retain evidence. Keep at least one independently verified, offsite recovery point.
- For large production databases, use managed PostgreSQL point-in-time recovery/WAL archiving in addition to logical dumps.

## CI validation boundary

CI checks shell syntax and retention safety behavior. It does not connect to a production database, perform an actual provider reconciliation, upload offsite backups, or prove the configured production scheduler and encryption-key recovery process.
