# Deployment and Operations — Phase 11.1

## Container deployment

The local Compose stack contains PostgreSQL, Redis, FastAPI, and the React/Nginx frontend. Backend and frontend containers run as non-root users. The API readiness check validates both PostgreSQL and Redis; the frontend waits for API readiness.

For production:
- Replace all local passwords and signing secrets.
- Use separate non-superuser runtime and privileged migration database roles.
- Do not expose PostgreSQL or Redis publicly.
- Restrict CORS to the exact production frontend origin.
- Terminate TLS at a trusted ingress/reverse proxy.
- Store provider credentials in a secret manager.
- Use managed PostgreSQL/Redis or secured private infrastructure with monitoring and encryption at rest.
- Run migrations as a controlled release step, not automatically on API startup.

## Backup

Create a custom-format PostgreSQL backup:

    bash scripts/backup_database.sh

The output is written to the ignored local `backups/` directory with restrictive file permissions. The script does not encrypt or upload backups. Production operators must encrypt backups, copy them offsite, define retention, and monitor backup success.

## Restore

Restore is destructive and requires explicit confirmation:

    CONFIRM_RESTORE=YES BACKUP_FILE=backups/sao_finance_YYYYMMDDTHHMMSSZ.dump bash scripts/restore_database.sh

Restore into a staging environment first. Because forced RLS is enabled, production restores must use a controlled break-glass database administrator role with the required RLS bypass privileges; never grant those privileges to the runtime API role. After restoring, verify:
- Alembic migration version
- organization and tenant row counts
- ledger debit/credit totals by organization and currency
- settlement batch and payment-attempt status consistency
- latest backup timestamp and application readiness

## Release gate

Do not launch with real customers until the team has completed provider certification, legal/compliance review, MFA and recovery workflows, email verification/password reset, monitoring/alerting, backup restore drills, load testing, and independent security assessment.
