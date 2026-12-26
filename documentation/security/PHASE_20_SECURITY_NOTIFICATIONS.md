# Phase 20 — Security notifications and suspicious-login monitoring

## Delivered

- The account security activity endpoint returns at most 50 recent `auth.*` audit events for the authenticated user only.
- The Account Security dashboard displays this event history alongside the existing device-session inventory.
- Best-effort email alerts cover:
  - Sign-in from a user-agent not previously recorded for the account.
  - Completed password reset.
  - MFA enabled or disabled, including privileged-role enrollment.
  - MFA recovery-code rotation.
  - Email verification completed.
  - Repeated failed sign-ins that trigger account lockout.
- Redis `SET NX` deduplication suppresses repeated copies of the same alert for five minutes.
- SMTP and Redis deduplication errors are logged server-side and do not fail login, MFA confirmation, or password reset.
- Email content contains no password, reset token, MFA secret, recovery code, access token, or refresh token.

## API

- `GET /api/v1/auth/security/activity`
  - Requires an authenticated account.
  - Returns `id`, `action`, `resource_type`, and `created_at`.
  - Filters by the authenticated user's actor ID and `auth.*` actions.
  - Returns newest events first, maximum 50.

## Detection limits and operational requirements

- New-device detection is a conservative heuristic based on whether the exact user-agent string has appeared in a prior session for the account. It is not a hardware fingerprint and can miss devices sharing a user-agent or flag legitimate browser changes.
- No IP geolocation or geographic anomaly claim is made.
- The existing login rate limiter and account lockout remain the primary automated abuse controls. The alert is emitted when the configured lockout threshold is reached.
- Email alerts require the existing SMTP settings (`SMTP_HOST`, `SMTP_FROM_EMAIL`, and applicable credentials) to be configured.
- Alerts are intentionally not user-disableable in this phase because they cover account-security events. A future preference design must not allow critical security notifications to be silently suppressed.
- Configure trusted reverse-proxy handling before relying on captured client IP metadata. User-agent and IP data should have a documented retention and privacy policy.

## Verification

- Backend CI must validate Python compilation, PostgreSQL migrations/tests, and backend container build.
- Frontend CI must validate TypeScript/Vite build, Playwright E2E, and frontend container build.
- Real SMTP delivery and domain authentication (SPF/DKIM/DMARC) remain deployment verification tasks.
