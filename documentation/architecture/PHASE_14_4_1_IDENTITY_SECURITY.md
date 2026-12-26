# Phase 14.4.1 — Identity context and append-only audit events

## Implemented in this slice

- Added `app.current_user_id` context setter. It is populated only after an access JWT has been validated and the corresponding active user loaded, or after a presented refresh token hash resolves to an active, unrevoked refresh session.
- Database dependency cleanup clears user, organization, and provider-webhook context before a pooled connection is returned.
- Added a PostgreSQL trigger that rejects UPDATE and DELETE on `audit_events`, including attempts made by the runtime application role.
- Added a PostgreSQL integration test proving that audit rows cannot be updated or deleted.

## Deliberately not enabled yet

- Membership RLS is not switched on in this migration. `/organizations/mine` must discover a user's memberships across tenants, while partner administrators must manage other users' memberships only inside the selected tenant. That requires a reviewed policy/helper-function design and updates to provisioning, invitation, bootstrap, and integration-test paths. A broad tenant policy would risk either breaking discovery or exposing cross-tenant membership records.
- Refresh-session RLS is not switched on yet. Login creates a session before an authenticated context exists; refresh must first resolve an opaque token hash to its owner. The trusted context hook is now available after that resolution, but a narrowly scoped lookup mechanism and tests under the NOBYPASSRLS runtime role are still required.
- Audit-event RLS is not switched on because the table intentionally contains both global security events (registration/login) and tenant-attributed events. A future design must separate those access paths without losing global authentication audit records.

## Security notes

The user context is a transaction/session setting managed by trusted backend code, not a value accepted from request payloads. It is cleared on dependency teardown to prevent connection-pool identity leakage. The trigger provides append-only row enforcement; it does not by itself provide tamper-proof external retention, privileged DBA protection, or a complete audit access-control policy.

This is an incremental hardening step, not a penetration test or production security certification.
