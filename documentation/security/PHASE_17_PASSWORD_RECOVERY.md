# Phase 17 — Password recovery and session revocation

## Delivered scope

- Public password-reset request endpoint with a generic response that does not disclose whether an email address is registered.
- Per-IP and per-address request throttles, plus an IP throttle for token confirmation.
- Cryptographically random reset token delivered through configurable SMTP. Only a SHA-256 digest is used as the Redis key; the raw token is never written to the database or application logs.
- Reset tokens expire after 15 minutes and are consumed atomically with Redis GETDEL.
- Password policy matches registration: 12–128 characters.
- Successful reset increments users.auth_token_version, revokes all active refresh sessions, and writes an immutable audit event.
- Access JWTs carry the user token version; authenticated requests reject tokens whose version no longer matches the database.
- Existing MFA configuration and recovery codes remain enabled after a password reset.
- React sign-in screen supports forgot-password request and reset-link completion.

## API

- POST /api/v1/auth/password-reset/request — body: {"email":"person@example.com"}; response is a generic 202 message when SMTP is configured.
- POST /api/v1/auth/password-reset/confirm — body: {"token":"...","new_password":"..."}; consumes the token and revokes prior sessions.

## Configuration

Set these in the untracked local .env or a production secret manager:

- SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD
- SMTP_FROM_EMAIL, SMTP_USE_SSL
- FRONTEND_BASE_URL
- PASSWORD_RESET_RATE_LIMIT

SMTP uses implicit TLS when SMTP_USE_SSL=true; otherwise it requires STARTTLS. Do not expose SMTP credentials or reset tokens in logs.

## Operational notes

- Redis availability is required for reset-token issuance, expiry, throttling and atomic consumption. If Redis is unavailable, the endpoints fail closed.
- If SMTP delivery fails, the endpoint keeps the generic public response and removes the newly created token. The server logs the delivery failure without including the reset token.
- Configure a real mail relay before enabling password recovery outside local development.
- A successful reset immediately invalidates previously issued access tokens and refresh sessions. Users must sign in again and complete MFA where enabled.
- This is a recovery workflow foundation, not a substitute for mailbox security, support identity verification, or an independent security assessment.
