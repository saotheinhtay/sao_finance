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
- [x] Backend PostgreSQL tests and backend Docker build (run 52013757753 succeeded).
- [x] Frontend MFA challenge, authenticator enrollment, QR code, recovery-code display, and account-security screen.
- [ ] WebAuthn/passkey support.

## Phase 16 — Privileged MFA and browser E2E
- [x] Password login handles MFA challenge without storing tokens before second-factor verification.
- [x] Authenticator enrollment, QR/manual provisioning, recovery-code UI and Playwright coverage.
- [x] Mandatory MFA policy for privileged finance roles and enrollment-only challenge for privileged users.
- [x] Enforce policy at authenticated API boundaries, refresh, and after privileged role assignment.
- [x] Backend PostgreSQL integration tests and CI validation.
- [x] Frontend TypeScript, Playwright E2E, and Docker build validation.

## Phase 17 — Password recovery
- [x] SMTP configuration and secure reset-link email delivery.
- [x] Rate-limited, enumeration-resistant reset requests; Redis token digests; 15-minute one-time tokens.
- [x] Revoke refresh sessions and invalidate access JWTs after reset.
- [x] Password-reset UI and Playwright browser coverage.
- [x] Backend CI run 52016570854 and frontend CI run 52016695486 succeeded.

## Phase 18 — Email verification and account activation
- [x] Verified status, 24-hour one-time links, Redis digest storage, resend throttling and audit events.
- [x] Require verification for new self-service registrations before normal login.
- [x] Frontend activation/resend flow and Playwright coverage.
- [x] Backend CI run 52019310983 and frontend CI run 52019252162 succeeded.

## Phase 19 — Session and device management
- [x] Session-bound access tokens and user-agent/IP metadata.
- [x] User-scoped session inventory, individual revocation, revoke-other-sessions, and immediate access-token invalidation.
- [x] Account-security UI and backend/browser E2E coverage.
- [x] Backend CI run 52019310983 and frontend CI run 52019252162 succeeded.

## Phase 20 — Security notifications
- [x] User-scoped authentication security activity feed.
- [x] Deduplicated best-effort email alerts for important authentication and account-security events.
- [x] Security activity history in dashboard.
- [x] Backend CI run 52020849112 and frontend CI run 52020782772 succeeded.

## Phase 21 — Production monitoring and observability
- [x] Structured JSON request logs with correlation IDs, route templates, response status, and latency; exclude query strings, bodies, and credentials.
- [x] Low-cardinality Prometheus request counters and latency histograms.
- [x] Opt-in bearer-token-protected /metrics endpoint; disabled by default.
- [x] Liveness alias and database/Redis readiness checks.
- [x] Backend compilation, PostgreSQL migrations/tests, Compose validation and Docker build passed (run 52021506433).
- [x] Frontend source unchanged; frontend CI not required.

## Phase 22 — Backup, restore, and disaster recovery
- [x] Custom-format PostgreSQL backup with restrictive local permissions.
- [x] SHA-256 sidecar and machine-readable backup manifest.
- [x] Optional GPG AES-256 encryption using a protected passphrase file.
- [x] Isolated temporary-database restore verification; production database is not overwritten.
- [x] Destructive restore requires explicit confirmation and checksum validation.
- [x] Retention defaults to dry-run, keeps newest verified backup sets, and preserves unverified files.
- [x] Add shell syntax and retention safety tests to CI.
- [x] Backup shell syntax, retention safety, PostgreSQL migrations, backend tests, and Docker build passed (run 52023603744: https://github.com/saotheinhtay/sao_finance/actions/runs/52023603744).
- [ ] Configure production scheduling, monitoring, offsite replication, approved retention, and RPO/RTO.
- [ ] Complete an operator-led restore drill from an offsite encrypted backup.

## Remaining production gates
- [ ] Independent security assessment and penetration testing.
- [ ] Frontend E2E and role-specific operational workflows.
- [ ] Real SMTP delivery, domain authentication (SPF/DKIM/DMARC), and recovery communications.
- [ ] Monitoring, alerting, encrypted offsite backups, and restore drills.
- [—] MMPay and PromptPay integrations are deferred; exclude provider onboarding, sandbox work, and live certification from the current project milestone.
- [ ] Legal/compliance authorization, deployment hardening, load tests, and pilot acceptance.

## Definition of done

The software foundation is implemented in stages, but SAO Finance is not approved for production money movement. Do not enable custody, stored value, transfers, FX, cash-in, or cash-out without applicable legal authorization and licensed-provider arrangements.

## Phase 23 — Production deployment hardening
- [x] Add production Compose overlay that keeps PostgreSQL and Redis private and binds API/frontend upstreams to loopback.
- [x] Run API container read-only with bounded /tmp, dropped Linux capabilities, and no-new-privileges.
- [x] Parameterize database administrator/runtime credentials; initialize runtime role from environment rather than hard-coded SQL password.
- [x] Enforce production startup validation for JWT secret, Fernet MFA key, HTTPS CORS/frontend URL, SMTP configuration, and metrics token.
- [x] Add production configuration tests and CI validation for the production Compose overlay and role initialization.
- [x] Production Compose validation, database-role initialization, PostgreSQL migrations, backend tests, and backend Docker build passed (run 52023950543: https://github.com/saotheinhtay/sao_finance/actions/runs/52023950543).
- [ ] Configure TLS reverse proxy, DNS, host firewall, external secrets, production SMTP, and deployment-specific resource sizing.
- [ ] Run production-like security, load, backup/restore, and failover drills.


## Phase 24 — Role-specific frontend workflow coverage
- [x] Add Playwright partner-admin coverage for mandatory MFA enrollment and merchant onboarding access.
- [x] Add Playwright cashier coverage for mandatory MFA enrollment and mock POS payment workflow access.
- [x] Assert partner admins do not see the holding-only partner creation form and cashiers do not see merchant onboarding.
- [x] TypeScript/Vite build, Playwright browser tests, and frontend Docker build passed (run 52024244543: https://github.com/saotheinhtay/sao_finance/actions/runs/52024244543).
- [ ] Add staging-backed browser tests with seeded PostgreSQL/Redis tenants and provider sandbox credentials.


## Phase 25 — Provider adapter contracts and webhook hardening
- [x] Bind provider-attempt idempotency keys to the original payment intent and reject cross-intent reuse.
- [x] Cover webhook duplicate replay, event-ID payload mutation, terminal-state conflicts, stale timestamps, and oversized payloads.
- [x] Add local mock-adapter contract tests and verify external providers remain disabled.
- [x] PostgreSQL migrations, backend tests (including adapter/idempotency/webhook cases), and backend Docker build passed (run 52024509739: https://github.com/saotheinhtay/sao_finance/actions/runs/52024509739).
- [—] External payment-provider integrations are deferred from the current delivery scope; no MMPay or PromptPay implementation is planned in this phase.



## Phase 26 — Sensitive payment-operation rate limiting
- [x] Add atomic Redis fixed-window limiter using Lua increment/expiry.
- [x] Apply per-tenant/user quotas to payment-intent and provider-attempt creation.
- [x] Hash identity material in Redis keys and fail closed on Redis outages.
- [x] Make limits configurable and test 429/Retry-After behavior, invalid settings, and Redis failure.
- [ ] Tune limits using production traffic and provider contract quotas.

## Phase 26 — Payment operation rate limiting
- [x] Add atomic Redis fixed-window limits for new POS payment intents and provider attempts.
- [x] Scope counters by organization and authenticated user while hashing identifiers in Redis keys.
- [x] Return HTTP 429 with Retry-After; fail closed with HTTP 503 if Redis is unavailable.
- [x] Preserve idempotent retries without consuming a new-operation allowance.
- [x] Add unit coverage for thresholds, expiry metadata, Redis failure, and invalid limits.
- [x] PostgreSQL migrations, full backend tests (including rate-limit and payment integration cases), and backend Docker build passed (run 52024797109: https://github.com/saotheinhtay/sao_finance/actions/runs/52024797109).
- [ ] Tune production limits from measured traffic and define monitored operational thresholds.


## Phase 27 — Continuous security analysis and dependency hygiene
- [x] Add scheduled CodeQL analysis for Python and JavaScript/TypeScript.
- [x] Add weekly Dependabot updates for pip, npm, GitHub Actions, and Docker.
- [x] CodeQL Python and JavaScript/TypeScript analysis completed successfully (runs 52024992298 and 52024997983).
- [ ] Review initial CodeQL findings and Dependabot update proposals.
- [x] Add source/image SBOM generation, container vulnerability scanning, and signed SBOM attestations.
- [ ] Add signed container-image releases and image-digest build provenance.
- [ ] Pin third-party GitHub Actions to reviewed full commit SHAs.


## Phase 28 — SBOM generation and container vulnerability reports
- [x] Build backend and frontend images in a dedicated supply-chain workflow.
- [x] Scan both images for HIGH/CRITICAL OS and library vulnerabilities.
- [x] Generate a CycloneDX source SBOM and retain scan reports as workflow artifacts.
- [x] Generate separate CycloneDX SBOMs for backend and frontend container images.
- [x] Create Sigstore-backed attestations for source and image SBOMs, plus SBOM artifact provenance.
- [x] Add a published-release gate that blocks releases when either image report contains HIGH/CRITICAL vulnerabilities (unfixed findings excluded).
- [ ] Verify the updated supply-chain workflow and review its first image-level findings.
- [ ] Publish images to GHCR and add signed image digests plus container-image build provenance.
- [ ] Review CodeQL and Dependabot findings; pin third-party GitHub Actions to reviewed full commit SHAs.



## Phase 30 — Member lifecycle management

- [x] Add partner-admin member activation/suspension endpoint with organization-scoped row locks.
- [x] Atomically synchronize member profile status and organization-level member access.
- [x] Record member lifecycle audit events and make repeated state updates idempotent.
- [x] Add backend tests for suspension, access revocation, idempotency, and cross-partner isolation.
- [x] Add partner dashboard controls and a Playwright member lifecycle workflow.
- [ ] Extend member enrollment/profile editing, duplicate handling, pagination metadata, and member self-service views.

## Core platform delivery sequence

The next delivery milestone prioritizes the operating platform in this order. MMPay and PromptPay integrations remain deferred and are excluded from this sequence.

1. Partner and branch operations — partner lifecycle, branch lifecycle, operational assignments, audit history, and tenant-scoped controls.
2. Member management — enrollment, member profiles, status lifecycle, duplicate prevention, and member-facing workflows.
3. Merchant POS — merchant/terminal operations, cashier workflows, payment intent controls, and transaction visibility using the local mock provider only.
4. Double-entry accounting — chart of accounts, posting rules, immutable journal entries, reversals, and trial-balance integrity.
5. Subscriptions and commissions — versioned commercial terms, effective dates, accruals, approvals, and partner statements.
6. Settlement and reconciliation — batch lifecycle, exception handling, approval separation, and ledger-linked reconciliation.
7. Security and production readiness — operational controls, independent security review, deployment evidence, backup/restore drills, observability, and pilot acceptance.

## Phase 29 — Partner and branch lifecycle operations
- [x] Add partner-admin branch activation/deactivation endpoint with row locking and audit events.
- [x] Make branch directory include inactive branches so administrators can reactivate them.
- [x] Add tests for branch deactivation audit, idempotent repeated state changes, and cross-partner branch isolation.
- [x] Add partner-admin frontend controls to create branches and activate/deactivate them.
- [ ] Add role-specific browser tests for branch lifecycle controls.
- [x] Add holding-super-admin partner activation/suspension API with tenant-scoped row locking, idempotency, and audit events.
- [x] Include inactive partners in the holding directory and add partner lifecycle controls.
- [x] Add partner-admin branch creation and lifecycle browser workflow coverage.
- [ ] Review operational branch assignments and add holding/partner lifecycle browser coverage.
