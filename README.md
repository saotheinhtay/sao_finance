# SAO Finance

A multi-tenant financial services platform connecting members, merchants, partners, branches, and authorized payment providers.

## Technology

- Frontend: React + TypeScript
- Backend: Python + FastAPI
- Database: PostgreSQL
- ORM and migrations: SQLAlchemy + Alembic
- Background processing: Redis + Celery
- Deployment: Docker

## Architecture principles

- Start as a modular monolith with explicit module boundaries.
- Isolate MMPay, PromptPay, and future payment providers behind adapters.
- Use a double-entry ledger; posted journal entries are immutable and corrected by reversal.
- Keep MMK and THB accounting separate; do not perform implicit foreign exchange.
- Make payment requests idempotent and verify provider webhooks cryptographically.
- Enforce tenant-scoped authorization and immutable audit logs.
- Do not custody funds or offer regulated payment, stored-value, FX, transfer, or cash-in/cash-out services without appropriate legal authorization and licensed-provider arrangements.

## Repository layout

```text
frontend/
  customer-app/
  merchant-pos/
  partner-portal/
  admin-dashboard/
backend/
  app/
  tests/
  alembic/
infrastructure/
  docker/
  monitoring/
  deployment/
documentation/
  architecture/
  api/
  database/
  business-rules/
```

## Getting started

See `documentation/` for the business model, architecture, database design, API outline, and roadmap. Backend and frontend setup instructions will be added with their foundations.

Never commit secrets. Use environment variables and keep local `.env` files out of Git.

## Project status

Repository foundation. Confirm provider capabilities, fees, settlement schedules, and permitted use cases against signed provider agreements before production integration.
