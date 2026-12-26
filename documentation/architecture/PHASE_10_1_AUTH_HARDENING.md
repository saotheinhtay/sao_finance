# Authentication Hardening — Phase 10.1

## Login protection

- Redis limits login requests by source IP to 10 attempts per rolling one-minute counter (configurable).
- If Redis is unavailable, login fails closed with HTTP 503 rather than silently disabling the limiter.
- Five consecutive failed passwords for a known active account trigger a 15-minute account lockout (configurable).
- The response remains generic for invalid credentials and locked accounts.
- Successful login resets the failed-attempt counter and lockout, records last_login_at, and writes an audit event.
- Failed and locked login attempts are audited without recording passwords or refresh tokens.

Configuration:
- LOGIN_RATE_LIMIT_PER_MINUTE
- LOGIN_LOCKOUT_ATTEMPTS
- LOGIN_LOCKOUT_MINUTES
- REDIS_URL

## Token lifecycle

Access tokens are short-lived. Refresh tokens are opaque, stored as SHA-256 hashes, rotated on refresh, and revoked on logout. The frontend keeps tokens in memory only. A production deployment should move refresh-token handling to Secure, HttpOnly, SameSite cookies.

## Readiness

- GET /health is a liveness response.
- GET /health/ready checks PostgreSQL and Redis and returns HTTP 503 if either dependency is unavailable.

## Still required before production

Password reset and email verification require an approved email delivery service. MFA requires an enrollment/recovery workflow and secure secret storage. These are not represented as completed features. Operational monitoring, backup/restore testing, incident response, and independent penetration testing remain mandatory.
