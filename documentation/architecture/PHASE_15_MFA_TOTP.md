# Phase 15 — TOTP multi-factor authentication

## Implemented on develop

- RFC 6238 TOTP enrollment and confirmation endpoints.
- Dedicated Fernet encryption key for pending and active TOTP secrets; no JWT-secret fallback.
- Password login returns a five-minute, purpose-bound MFA challenge for enrolled accounts and does not issue access/refresh tokens before factor verification.
- TOTP verification accepts a one-step clock-skew window and stores the last accepted counter to reject code replay.
- Recovery codes are generated once, stored as Argon2 password hashes, consumed transactionally, and never returned again.
- MFA challenge IDs are consumed once in Redis; if Redis is unavailable, MFA login fails closed.
- MFA enrollment and disable revoke existing refresh sessions.
- Refresh rotation rejects any surviving pre-MFA refresh session for an MFA-enabled user.
- Recovery-code table has forced PostgreSQL RLS scoped to the authenticated user.
- Audit events cover enrollment, enable/disable, challenge issuance, successful TOTP/recovery login, and recovery-code regeneration.

## API endpoints

1. POST /api/v1/auth/mfa/enroll — authenticated; returns a secret and otpauth provisioning URI for QR rendering.
2. POST /api/v1/auth/mfa/confirm — authenticated; verifies initial code, enables MFA, revokes refresh sessions, and returns ten one-time recovery codes.
3. POST /api/v1/auth/login — password step; returns mfa_required and mfa_challenge_token when MFA is enabled.
4. POST /api/v1/auth/login/mfa — exchange challenge plus TOTP or recovery code for access/refresh tokens.
5. POST /api/v1/auth/mfa/recovery-codes — authenticated; verify TOTP and rotate recovery codes.
6. POST /api/v1/auth/mfa/disable — authenticated; require password plus TOTP or recovery code, then revoke refresh sessions.

## Configuration

Generate a dedicated Fernet key using the cryptography library and set it as MFA_ENCRYPTION_KEY in an untracked local .env or production secret manager. Never commit the key. Back it up securely: losing it makes encrypted TOTP secrets undecryptable. Rotate it only through a planned re-encryption procedure.

## Security and release notes

- Keep recovery codes private; the API displays them only when enrollment is confirmed or codes are regenerated.
- TOTP provisioning URI contains the shared secret. Deliver it only over TLS and do not log it.
- WebAuthn/passkeys remain a future enhancement.
- Frontend login MFA challenge, manual authenticator enrollment, recovery-code display/rotation, and disable controls are implemented. QR-code rendering and browser E2E tests remain outstanding.
- Backend CI run 52013757753 passed migration, all 52 backend tests, and Docker build. Frontend type-check/build passed on the MFA UI commit; final frontend container build was still running at documentation update time. No production security certification is claimed.
\n## Frontend usage\n\nAfter sign-in, open Account security. Enable authenticator MFA, add the displayed setup key or provisioning URI to an authenticator app, and confirm a current six-digit code. Save the ten recovery codes. The login screen will request TOTP or a recovery code after password verification.\n