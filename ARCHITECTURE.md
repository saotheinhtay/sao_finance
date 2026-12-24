# SAO Finance — System Architecture

## Technology
- Frontend: React + TypeScript.
- Backend: Python + FastAPI.
- Persistence: PostgreSQL, SQLAlchemy, Alembic.
- Async jobs: Redis + Celery.
- Deployment: Docker; CI via GitHub Actions.
- Observability: structured logs, metrics, tracing, Prometheus/Grafana.

## Architecture style
Begin with a modular monolith. Keep domain modules independently testable and communicate through explicit service interfaces and domain events. Split services only when scale, team ownership, or operational isolation justifies the cost.

## Tenant hierarchy
SAO Holding / HQ → partner companies → branches → merchants and members.

Every tenant-owned record must carry a tenant or organization scope. Enforce scope in service-layer authorization and consider PostgreSQL Row-Level Security as defense in depth. Never trust a tenant identifier supplied by a client without checking the authenticated user's membership and permissions.

## Core modules
- identity and access control (RBAC)
- organizations and branches
- members and membership tiers
- merchants and POS
- partners and partner agreements
- payments and provider adapters
- wallets (only if legally authorized)
- double-entry ledger
- commissions and subscriptions
- settlement and reconciliation
- rewards
- compliance, audit, and reporting

## Provider adapter boundary
Provider-specific details belong in adapters, not payment domain logic. A normalized adapter contract may expose create_payment, verify_payment, process_webhook, refund_payment, and query_status. Implement only operations actually supported by the signed provider contract. Keep MMPay and PromptPay adapters independent.

PromptPay merchant acceptance should be integrated through a participating Thai bank, acquirer, or authorized PSP. Do not assume a universal direct merchant API.

## Payment lifecycle
CREATED → PENDING → SUCCEEDED → CLEARED → SETTLED
Alternative terminal/exception states: FAILED, REFUNDED, REVERSED.

A provider success response or webhook is not by itself proof that funds have settled. Reconcile provider references and settlement reports.

## Security
- OAuth2/JWT with short-lived access tokens and refresh-token rotation.
- Role and permission checks at every API boundary.
- MFA-ready authentication.
- Signed webhook verification, timestamp tolerance, replay protection, and idempotency.
- Encryption in transit and at rest; secrets in a secret manager.
- Immutable audit trail for privileged and financial actions.
- Rate limiting, input validation, dependency scanning, and tested backups.
