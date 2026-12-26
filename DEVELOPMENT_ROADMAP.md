# SAO Finance — Development Roadmap

Target branch: `develop`

## Phase 1 — Foundation
- [x] FastAPI, React/TypeScript, PostgreSQL, SQLAlchemy, Alembic, Redis, Docker, and CI foundations.
- [x] Environment-based configuration and health/readiness endpoints.
- [x] Docker Compose local stack and non-root application containers.

## Phase 2 — Identity, tenancy, and access
- [x] Users, organizations, branches, memberships, role checks, audit events, JWT access tokens, and rotating hashed refresh sessions.
- [x] Holding super-admin partner provisioning and partner-admin branch/member administration.
- [x] Controlled one-time first-HQ/first-super-admin bootstrap command.
- [x] PostgreSQL forced RLS on operational, ledger, commercial, settlement, and loyalty tables.
- [x] Separate non-superuser runtime DB role and privileged migration role.
- [x] Redis per-IP login rate limiting and per-account timed lockout.
- [x] One-time organization invitations for branch managers, cashiers, and members; invitation acceptance provisions memberships and member profiles.
- [x] Database-enforced branch/organization consistency for branch-scoped memberships.
- Remaining: email delivery integration, email verification/password reset, MFA enrollment/recovery, and independent security assessment.

## Phase 3 — Members, merchants, and POS
- [x] Partner member enrollment and paginated member directory.
- [x] Branch-scoped merchant onboarding, status controls, and paginated directory.
- [x] Branch-scoped cashier/manager payment intents with idempotency, expiry, and strict MMK/THB separation.
- [x] Optional member link on POS intents and one-use reward voucher application before payment submission.
- [x] Branch-scoped payment intent directory.
- Remaining: POS cancellation/expiry worker, full cashier create/approve UI workflows, customer/member self-service, and operational exception handling.

## Phase 4 — Financial core
- [x] Tenant-scoped MMK and THB charts of accounts.
- [x] Double-entry journal posting, integer minor units, currency consistency, idempotency, reversals, database balance constraints, and immutable posted entries.
- [x] Settlement approval posts a balanced cash/merchant-payable journal in the same transaction.
- Remaining: account balance projections, fee/commission allocation journals, period close, financial reporting, and property-based accounting tests.

## Phase 5 — Provider integration framework
- [x] Provider adapter contract, local mock adapter, provider registry, and payment-attempt persistence.
- [x] Signed webhook verification, timestamp tolerance, replay protection, idempotent event receipts, and distinct payment-success/settlement states.
- [x] Provider capability endpoint and UI visibility for verified versus unverified capabilities.
- External gate: live MMPay and PromptPay adapters are not implemented. Official API specifications, merchant onboarding, production credentials, settlement/fee rules, and legal authorization are required before enabling live processing.
- Remaining: provider status inquiry, refunds, payouts, transfers, cash-in, and cash-out only after each provider confirms support and authorization.

## Phase 6 — Commercial engine
- [x] Global subscription plans with MMK/THB pricing and partner-level subscription records.
- [x] Versioned hybrid fixed-plus-basis-point commission rules.
- [x] Fee quote calculator with customer fee zero by default, partner share, provider cost, and estimated platform margin.
- Remaining: subscription billing/renewal collection, entitlement enforcement at provisioning, partner approval workflows, and reconciliation-backed actual margin reporting.

## Phase 7 — Settlement and reconciliation
- [x] Provider statement batch import using structured JSON.
- [x] Match by tenant, provider, provider reference, amount, and currency.
- [x] Exception state for unmatched/mismatched lines.
- [x] Dual-control approval; importer cannot approve their own batch.
- [x] Approved batch settles attempts and posts a balanced journal entry.
- Remaining: CSV/provider-specific statement ingestion, exception correction workflow, fee allocation, reserves/chargebacks, payouts, and merchant payable reporting.

## Phase 8 — Loyalty and rewards
- [x] Currency-aware partner loyalty programs.
- [x] Immutable non-cash points ledger; points earn only after approved settlement.
- [x] Lifetime-earned tier definitions and member profile.
- [x] One-use reward vouchers redeemed with points and applied as capped POS discounts.
- Remaining: point expiry/adjustments, automatic tier discounts, campaign/lucky-draw engine, and reward analytics.

## Phase 9 — Frontend
- [x] React/TypeScript dashboard with login, organization selector, overview, partner directory and onboarding form, members, invitation management, merchant directory, onboarding and activation/suspension controls, mock POS payment creation and QR attempt flow, providers, settlements, accounting, commercial, and loyalty views.
- [x] In-memory access/refresh token handling with refresh rotation.
- Remaining: operational create/edit/approve forms, richer charts/reports, role-specific navigation, and cookie-based refresh tokens for production.

## Phase 10 — Security and operations
- [x] PostgreSQL + Redis readiness endpoint.
- [x] Forced tenant RLS with tenant context cleanup and signed-webhook-only provider lookup exception.
- [x] Redis login rate limiting and timed account lockout.
- [x] Non-root containers, Docker health checks, restart policies, and explicit CORS allowlist.
- [x] PostgreSQL backup and guarded restore scripts/runbook.
- Remaining: MFA, password recovery, email verification, monitoring/alerting, encrypted offsite backups, retention/RPO/RTO, restore drills, load tests, and penetration testing.

## Phase 11 — Build and release verification
- [x] Backend CI: compile, PostgreSQL migrations, tests under non-superuser RLS role, Compose validation, and backend Docker build.
- [x] Frontend CI: TypeScript/Vite build and frontend Docker build.
- [ ] Execute migrations and bootstrap in the target deployment environment.
- [ ] Complete provider certification, legal/compliance sign-off, and pilot acceptance testing.

## Phase 14 — Security and financial integrity hardening
- [x] Enforce that branch-scoped memberships reference a branch belonging to the same organization at the database level.
- [x] Add PostgreSQL integration coverage for partner/branch authorization boundaries and cross-tenant member, merchant, and ledger directory access.
- [ ] Complete cross-tenant authorization integration tests for every tenant-owned API resource.\n- [x] Extend cross-tenant API denial coverage to commercial rules, subscriptions, settlements, loyalty programs, invitations, provider attempts, POS intent listing, and journal reversal/listing; see PHASE_14_6_CROSS_TENANT_API_TESTS.md.
- [x] Add property-based tests for ledger balance, idempotency, and currency isolation (CI verified on commit 832422de).
- [x] Complete source-level identity, audit-event, and tenant RLS review; remediation findings are documented in PHASE_14_4_IDENTITY_AUDIT_RLS_REVIEW.md.
- [x] Add trusted authenticated-user context lifecycle and database-enforced append-only audit events.
- [x] Enable user-scoped membership discovery and selected-tenant membership RLS.
- [x] Enable refresh-session RLS with one-token pre-auth lookup and authenticated owner-scoped rotation/logout.
- [x] Make audit actor/organization references RESTRICT so deletes cannot rewrite immutable audit rows; clear pooled context before and after each request.
- [x] Complete tenant-scoped audit-event read/write policies, preserving private global authentication events.
- [x] Add database guard and integration tests for holding-to-partner hierarchy boundaries.
- [x] Add PostgreSQL concurrency integration tests for one-time invitation acceptance, POS idempotency-key replay, and settlement approval serialization.
- [x] Verify invitation acceptance, POS idempotency replay, and settlement approval concurrency tests in CI (run 52012114698 succeeded after the POS tenant-context correction).

## Definition of done

The software foundation and development dashboard are implemented, but SAO Finance is not yet approved for production money movement. Live provider integrations, regulatory authorization, account/security recovery workflows, operational deployment, and production acceptance remain external release gates. Never enable customer funds custody, stored value, transfers, FX, cash-in, or cash-out without the required legal authorization and licensed-provider arrangements.
