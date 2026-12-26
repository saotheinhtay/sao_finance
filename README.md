# SAO Finance

SAO Finance is a multi-tenant financial operations platform connecting SAO Holding, partner organizations, branches, merchants, members, and authorized payment providers.

## Technology

- Frontend: React 19, TypeScript, Vite
- Backend: Python 3.12, FastAPI
- Database: PostgreSQL 16
- ORM and migrations: SQLAlchemy 2, Alembic
- Background processing foundation: Redis
- Deployment: Docker Compose

## Architecture principles

- Modular monolith with explicit domain boundaries.
- Holding → partner → branch → merchant/member hierarchy.
- Tenant-scoped authorization; URL identifiers never prove access.
- Double-entry ledger with integer minor units, separate MMK/THB books, balanced postings, immutable journal records, and reversals.
- A provider boundary isolates local mock payment flows from future external payment rails; external provider integrations are outside the current delivery scope.
- Signed webhooks, timestamp tolerance, idempotency, and replay protection.
- Provider payment success is not settlement. Reconciliation and dual-control approval precede settlement accounting.
- Loyalty points are non-cash rewards, separate from money balances.
- Never commit secrets. Use environment variables or a secret manager.
- Do not custody customer funds or provide regulated payment, stored-value, FX, transfer, or cash-in/cash-out services without appropriate legal authorization and licensed-provider arrangements.

## Local development

Requirements: Docker Engine and Docker Compose.

1. Create the local environment file:

       cp .env.example .env

2. Replace SECRET_KEY and MOCK_WEBHOOK_SECRET with local random values. Do not use production credentials in a development environment. The Postgres init script creates a non-superuser `sao_app` role for API traffic; Alembic uses the separate privileged `MIGRATION_DATABASE_URL`.

3. Build and start the stack:

       docker compose up --build -d

4. Apply the database migrations:

       docker compose exec api alembic upgrade head

   The API runtime connects as `sao_app` (subject to forced row-level security). Alembic connects as `sao` through `MIGRATION_DATABASE_URL`. For an existing Postgres volume created before the app-role init script was added, create the role once with:

       docker compose exec -T db psql -U sao -d sao_finance < docker/postgres/init/01-create-app-role.sql

5. Create the initial SAO Holding organization and first super-admin. This is a one-time interactive operation:

       docker compose exec -e SAO_ALLOW_INITIAL_BOOTSTRAP=true api python -m scripts.bootstrap_holding

   Remove the bootstrap opt-in after the operation. See documentation/operations/INITIAL_ADMIN_BOOTSTRAP.md.

6. Open the frontend and API documentation:
   - Dashboard: http://localhost:5173
   - FastAPI OpenAPI UI: http://localhost:8000/docs
   - Liveness check: http://localhost:8000/health
   - Readiness check (PostgreSQL + Redis): http://localhost:8000/health/ready

The frontend uses an in-memory access/refresh token session. Reloading the page requires signing in again. Production deployment should use Secure, HttpOnly, SameSite refresh-token cookies and a strict CORS allowlist.

## Current implemented modules

- Authentication, refresh-token rotation, Redis IP rate limiting, timed account lockout, audit events, organization and branch administration.
- One-time partner invitations for branch managers, cashiers, and members; raw tokens are returned once for manual secure delivery.
- Partner-scoped member profiles, one-time staff/member invitations, and merchant onboarding/approval.
- Branch-scoped POS payment intents and idempotency, merchant activation/suspension, and mock cashier payment request/QR flow.
- Immutable double-entry ledger, MMK/THB separation, and reversals.
- Mock provider adapter, signed webhooks, replay protection.
- Subscription plans, versioned hybrid commission rules, and fee quotes.
- Provider settlement matching, dual-control approval, and settlement journal posting.
- Non-cash loyalty points, tiers, reward vouchers, and POS discounts.
- React operations dashboard with organization-aware navigation.

## External payment-provider scope

MMPay and PromptPay are deferred and excluded from the current SAO Finance delivery scope. Do not implement their APIs, credentials, webhooks, sandbox flows, or live payment certification as part of the current milestone. Continue using the local mock provider for development and testing. The generic provider boundary may remain as an architectural seam for a separately approved future phase; it does not imply an active provider integration.

## Verification

GitHub Actions runs:
- Backend: Python compilation, PostgreSQL 16 migration chain, and pytest.
- Frontend: TypeScript type-check and Vite production build.

A green CI run verifies the code at its commit; it does not mean the local bootstrap has been run or that external payment providers have approved the platform.
