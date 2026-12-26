# SAO Finance — Development Roadmap

## Phase 1 — Foundation
- Repository conventions, architecture decisions, CI, Docker development environment.
- FastAPI and React application skeletons.
- PostgreSQL, SQLAlchemy, Alembic, configuration, health checks.

## Phase 2 — Identity and tenancy
- [x] Initial identity/tenancy schema, password hashing, JWT access tokens, rotating refresh sessions, and authentication endpoints.
- [x] Membership-scoped role foundation, organization membership listing, and authentication audit events.
- [x] Holding-super-admin partner provisioning, partner-admin branch management, constrained operational membership assignment, and scoped authorization helpers.
- [x] One-time, fail-closed CLI bootstrap for the initial holding tenant and super-admin (execution still required in the deployment environment).
- [x] Branch-scoped authorization helper and PostgreSQL partial unique indexes that correctly enforce nullable branch membership scope.
- Remaining: execute bootstrap and migrations in the controlled environment, end-to-end cross-tenant API tests, invitations, MFA, rate limiting, and security hardening.

## Phase 3 — Members, merchants, and POS
- [x] Organization-scoped member profile model, migration, partner-admin enrollment and paginated member directory.
- [x] Branch-scoped merchant profile model, migration, partner-admin onboarding and paginated tenant directory.
- [x] Audited merchant activation/suspension workflow for partner admins.
- [x] Branch-scoped cashier/branch-manager POS payment-intent creation with idempotency, 15-minute expiry, and strict MMK/THB currency separation.
- Remaining: member self-service/invitations, POS cancellation and expiry worker, provider adapter submission, QR/payment handoff, and end-to-end POS tests.
- Subscription plan and entitlement foundations.

## Phase 4 — Financial core
- [x] Tenant-scoped chart of accounts for MMK and THB.
- [x] Double-entry journal posting with positive integer minor units, per-entry currency consistency, idempotency, and reversal entries.
- [x] Database-enforced journal immutability and deferred balance constraints.
- Remaining: ledger posting integration with verified provider settlement, account balance projections, financial property-based and end-to-end tests, period close, and reconciliation.

## Phase 5 — Provider integrations
- [x] Provider adapter protocol, local mock adapter, payment-attempt persistence, and provider registry.
- [x] HMAC-SHA256 signed webhook verification, timestamp tolerance, event replay protection, and separate payment-success versus settlement states.
- Remaining: implement MMPay and PromptPay provider-specific request/signature/status adapters after official onboarding documents and credentials are supplied; provider status inquiry, refunds and payouts only where supported.

## Phase 6 — Commercial engine
- [x] Global subscription plans with MMK/THB pricing, partner-level subscription records, and branch/merchant entitlement limits.
- [x] Versioned partner commission rules with effective windows and hybrid fixed-plus-basis-point pricing.
- [x] Fee quote calculation separating merchant fees, optional customer fees (zero by default), partner commission, provider cost, and estimated platform margin.
- Remaining: subscription invoicing/renewal collection, plan entitlement enforcement on branch/merchant provisioning, approval workflows, and reconciliation-backed actual margin reporting.

## Phase 7 — Settlement and reconciliation
- [x] Provider settlement statement batch import, reference/amount/currency matching, and exception statuses.
- [x] Dual-control approval: importer cannot approve their own batch; approved attempts become settled.
- [x] Settlement approval posts a balanced journal entry (debit bank cash asset, credit merchant payable liability) in the same database transaction.
- Remaining: CSV statement ingestion, exception resolution/re-import, provider-specific settlement adapters, fee/commission allocation journals, and payable reporting.

## Phase 8 — Rewards, analytics, and launch readiness
- Non-cash loyalty points and tier rules.
- Operational dashboards, security review, load tests, disaster recovery, and pilot rollout.

## Definition of done
Each phase requires reviewed migrations, automated tests, authorization tests, documentation, observability, and an explicit security/regulatory review where financial activity is involved.
