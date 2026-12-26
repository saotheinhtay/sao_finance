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
- [x] Verify migration, backend tests (52 passed), and backend Docker build in CI; run 52013757753 succeeded.
- [x] Frontend MFA challenge, authenticator enrollment, QR code and manual provisioning URI/setup key, recovery-code display, and account-security screen.
- [ ] WebAuthn/passkey support.

## Phase 16 — Frontend MFA delivery
- [x] Password login handles MFA challenge without storing tokens before second-factor verification.
- [x] TOTP and recovery-code login UI.
- [x] Authenticator enrollment with QR code and manual provisioning URI/setup key.
- [x] Playwright browser test for MFA challenge login and QR enrollment/confirmation.
- [x] Verify TypeScript build, Playwright browser E2E suite, and frontend Docker build in CI; run 52014539644 succeeded.
- [x] Define mandatory MFA policy for privileged finance roles in `documentation/security/PHASE_16_1_PRIVILEGED_MFA_POLICY.md`.
- [x] Add centralized active-membership role detection and enforce MFA at authenticated API boundaries.
- [x] Require a purpose-bound, short-lived enrollment challenge for privileged users without MFA; do not issue access/refresh tokens before TOTP confirmation.
- [x] Enforce the policy on refresh and on existing access tokens after privileged role assignment.
- [x] Add PostgreSQL integration tests for privileged enrollment, challenge-token rejection, replay, and role-upgrade access blocking.
- [x] Verify Phase 16.1 backend CI, resolve test-fixture and TOTP validation issues, and confirm migrations, PostgreSQL tests, and backend Docker build; run 52015647914 succeeded.
- [x] Update frontend to distinguish `privileged_enrollment` from ordinary MFA login challenges; add QR enrollment, TOTP confirmation, one-time recovery-code display, and a browser E2E test. Frontend CI run 52015614670 succeeded.

## Phase 17 — Password recovery
- [x] Add SMTP configuration and secure reset-link email delivery.
- [x] Add rate-limited, enumeration-resistant password-reset request endpoint.
- [x] Store only token digests in Redis; enforce 15-minute expiry and atomic one-time consumption.
- [x] Revoke refresh sessions and increment user access-token version after reset.
- [x] Reject access JWTs with stale token versions on every authenticated request.
- [x] Add password-reset UI and Playwright browser coverage.
- [x] Add PostgreSQL integration coverage for one-time reset, password replacement, session revocation, and replay rejection.
- [x] Verify backend PostgreSQL migrations/tests and backend Docker build (run 52016570854 succeeded).
- [x] Verify frontend TypeScript build, Playwright recovery E2E, and frontend Docker build (run 52016695486 succeeded).

## Phase 18 — Email verification and account activation
- [x] Add verified status and verification timestamp with backward-compatible migration defaults.
- [x] Require verification for new self-service registrations before issuing normal login/MFA challenges or application tokens.
- [x] Add 24-hour one-time verification links with Redis digest keys and atomic token consumption.
- [x] Add generic, rate-limited verification resend and audit successful activation.
- [x] Add frontend activation and resend flows with Playwright coverage.
- [ ] Verify backend PostgreSQL migrations/tests and backend Docker build in CI.
- [ ] Verify frontend TypeScript build, Playwright E2E, and frontend Docker build in CI.

## Phase 19 — Session and device management
- [x] Bind newly issued access tokens to persisted refresh-session IDs.
- [x] Capture user-agent, client IP, creation, expiry, and activity metadata for device sessions.
- [x] Add user-scoped session inventory and single-session revocation APIs.
- [x] Add revoke-other-sessions endpoint that preserves the current session.
- [x] Enforce session revocation on authenticated requests so revoked session access tokens fail immediately.
- [x] Add account-security UI for device review, per-session revocation, and sign-out-other-devices.
- [x] Add backend and browser E2E coverage for session inventory and revocation.
- [x] Verify backend PostgreSQL migrations, all backend tests, and backend Docker build in CI; run 52019310983 succeeded.
- [x] Verify frontend TypeScript build, Playwright E2E, and frontend Docker build in CI; run 52019252162 succeeded.

## Phase 20 — Security notifications and suspicious-login monitoring
- [x] Reuse immutable authentication audit events as a user-scoped security activity feed (latest 50 events).
- [x] Send deduplicated best-effort email alerts for new-device sign-ins, password resets, MFA changes, recovery-code rotation, and account lockout after repeated failed sign-ins.
- [x] Ensure notification delivery or Redis deduplication failures never interrupt authentication or account recovery.
- [x] Add Account Security activity history to the React dashboard.
- [x] Verify backend Python compilation, PostgreSQL migrations/tests, and backend Docker build in CI; run 52020849112 succeeded.
- [x] Verify frontend TypeScript/Vite build, Playwright E2E, and frontend Docker build in CI; run 52020782772 succeeded.

## Phase 21 — Production monitoring and observability
- [x] Add structured JSON request logs with correlation IDs, route templates, response status, and latency; exclude query strings, request bodies, and credentials.
- [x] Add low-cardinality Prometheus request counters and latency histograms.
- [x] Add an opt-in, bearer-token-protected `/metrics` endpoint; disabled by default.
- [x] Add liveness alias and preserve database/Redis readiness checks.
- [x] Verify backend Python compilation, PostgreSQL migrations/tests, and backend Docker build in CI.
- [x] Confirm frontend source unchanged; frontend CI not required for this backend-only phase.

## Remaining production gates
- [ ] Independent security assessment and penetration testing.
- [ ] Frontend E2E and role-specific operational workflows.
- [ ] Real SMTP delivery, domain authentication (SPF/DKIM/DMARC), and recovery communications.
- [ ] Monitoring, alerting, encrypted offsite backups, and restore drills.
- [ ] Live MMPay/PromptPay integration and provider certification.
- [ ] Legal/compliance authorization, deployment hardening, load tests, and pilot acceptance.

## Definition of done

The software foundation is implemented in stages, but SAO Finance is not approved for production money movement. Do not enable custody, stored value, transfers, FX, cash-in, or cash-out without applicable legal authorization and licensed-provider arrangements.
