# SAO Finance — Development Roadmap

Target branch: develop

## Phase 1 — Foundation
- [x] FastAPI, React/TypeScript, PostgreSQL, SQLAlchemy, Alembic, Redis, Docker, and CI foundations.
- [x] Environment-based configuration and health/readiness endpoints.

## Phase 2 — Identity, tenancy, and access
- [x] Users, organizations, branches, memberships, role checks, audit events, JWT access tokens, and rotating hashed refresh sessions.
- [x] Holding super-admin partner provisioning and partner-admin branch/member administration.
- [x] PostgreSQL forced RLS, separate runtime/migration roles, login rate limiting and account lockout.
- [x] One-time invitations and database-enforced branch/organization membership integrity.

## Phase 14 — Security and financial integrity hardening
- [x] Cross-tenant API authorization tests across tenant-owned resources.
- [x] Property-based double-entry, idempotency, and currency-isolation tests.
- [x] Identity, audit-event, RLS, organization hierarchy, and concurrency integrity hardening.
- [x] Complete CI verified for commit cf4611f (run 52012896969).

## Phase 15 — Multi-factor authentication
- [x] TOTP enrollment, encrypted secret storage, verification, replay prevention, and one-time challenge login.
- [x] Argon2-hashed, single-use recovery codes and forced user-scoped RLS.
- [x] Refresh-session invalidation on MFA enrollment/disable and MFA-aware refresh behavior.
- [ ] Verify migrations and complete backend test suite in CI.
- [ ] Frontend MFA challenge, enrollment QR, recovery-code display, and account-security screens.
- [ ] WebAuthn/passkey support.

## Remaining production gates
- [ ] Independent security assessment and penetration testing.
- [ ] Frontend E2E and role-specific operational workflows.
- [ ] Email verification, password reset, and recovery communications.
- [ ] Monitoring, alerting, encrypted offsite backups, and restore drills.
- [ ] Live MMPay/PromptPay integration and provider certification.
- [ ] Legal/compliance authorization, deployment hardening, load tests, and pilot acceptance.

## Definition of done

The software foundation is implemented in stages, but SAO Finance is not approved for production money movement. Do not enable custody, stored value, transfers, FX, cash-in, or cash-out without applicable legal authorization and licensed-provider arrangements.
