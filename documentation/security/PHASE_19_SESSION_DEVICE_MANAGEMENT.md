# Phase 19 — Session and device management

## Delivered behavior

- Every newly issued access token includes a session identifier (`sid`) tied to a persisted refresh-session row.
- Session records capture user-agent, client IP address, creation time, last-used time, expiry, and revocation state.
- Authenticated requests validate that the token's session exists, belongs to the authenticated user, remains unrevoked, and has not expired. Revocation therefore invalidates the access token immediately rather than waiting for its JWT expiry.
- Users can list their own sessions, revoke a selected session, and revoke all other sessions while preserving the current one.
- Session inventory includes current-device identification and active/revoked/expired status.
- All session revocation operations are recorded in the audit log.
- The account security screen provides a session list, per-device revoke, and sign-out-other-devices controls. Revoking the current device clears the local app session.

## API

- `GET /api/v1/auth/sessions` — list the authenticated user's sessions.
- `DELETE /api/v1/auth/sessions/{session_id}` — revoke one owned session.
- `DELETE /api/v1/auth/sessions/revoke-others` — revoke all other active sessions, preserving the current session.

All endpoints are authenticated and scoped to the current user. A caller cannot revoke another user's session by supplying its UUID.

## Database

Migration `0023_session_device_metadata` adds nullable `user_agent`, `ip_address`, and `last_used_at` columns to `refresh_sessions`. Existing sessions remain compatible. New access tokens are bound to their session UUID.

## Compatibility

Tokens issued before this phase do not contain a session identifier. They remain valid under the existing user/token-version/MFA checks until their normal expiry; new tokens are session-bound and immediately revocable. Users should sign in again after deployment to receive session-bound tokens.

## Privacy and operational notes

- User-agent and IP metadata are personal data. Production deployments should define a retention period, restrict administrative access, and disclose this collection in the privacy notice.
- The recorded client IP is taken from the direct request peer. Deployments behind a reverse proxy should configure trusted proxy handling rather than trusting arbitrary client-supplied forwarding headers.
- Device identification is based on the user-agent string and is descriptive, not cryptographic device attestation.
- Session revocation does not replace password reset, MFA, fraud monitoring, or incident response.
