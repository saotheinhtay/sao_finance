# Phase 18 — Email verification and account activation

## Behavior

- New self-service registrations are created with `email_verified=false` and receive no access or refresh tokens.
- Existing accounts are preserved as verified by the migration's safe server default. Provisioned staff/service accounts created outside self-registration retain existing behavior.
- The initial verification email contains a random 48-byte URL-safe token. Redis stores only the SHA-256 digest-derived key, with a 24-hour TTL.
- Verification uses Redis `GETDEL` for atomic, one-time consumption. A successful confirmation records `email_verified_at` and an append-only audit event.
- Password login checks the password first, then blocks unverified accounts with HTTP 403 and code `email_verification_required`. No MFA challenge or application tokens are issued before email verification.
- Resend responses are generic to reduce account enumeration. Requests are throttled per IP and email using Redis counters.
- Email delivery uses the existing SMTP configuration and frontend base URL. Failed delivery removes the newly issued token; users can request another link.

## API

- `POST /api/v1/auth/register` — creates an unverified account and sends the activation email.
- `POST /api/v1/auth/email-verification/request` — generic, rate-limited resend endpoint.
- `POST /api/v1/auth/email-verification/confirm` — consumes a one-time token and activates the account.

## Database

Migration `0022_email_verification` adds:

- `users.email_verified` — non-null boolean, existing rows default to true.
- `users.email_verified_at` — nullable timestamp set on successful confirmation.

The ORM model defaults provisioned accounts to verified for backward compatibility; the public registration endpoint explicitly sets the flag to false.

## Frontend

- Login screen explains that unverified users must activate their account and provides a resend flow.
- Email links open the activation screen using `verify_email_token`.
- Successful activation returns the user to sign-in.
- Playwright coverage exercises login blocking, resend, and link confirmation.

## Configuration and operations

- Reuses `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_SSL`, and `FRONTEND_BASE_URL`.
- `EMAIL_VERIFICATION_RATE_LIMIT` defaults to 5 requests per 15-minute window per IP and email.
- Configure SMTP credentials in an untracked local `.env` or a production secret manager. Never commit credentials.
- CI mocks email delivery. A real SMTP provider delivery test and domain authentication (SPF, DKIM, DMARC) remain deployment tasks.

## Security notes

- Raw verification tokens are never logged or persisted in the database.
- A token is valid for 24 hours and cannot be replayed after consumption.
- Existing accounts are not silently locked out by this rollout. Only new public registrations require verification.
- Account activation confirms mailbox control; it is not KYC, identity proofing, sanctions screening, or authorization to provide regulated financial services.
