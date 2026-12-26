# Phase 14.4.1 — Identity context, RLS, and append-only audit events

## Implemented

- Added `app.current_user_id`, populated only after access-token verification and active-user lookup, or after a presented refresh-token hash resolves to an active, unrevoked session.
- Added `app.current_refresh_token_hash` for the pre-authentication refresh lookup. Before authentication, RLS exposes only the row matching the presented hash. After resolving the owner, refresh rotation and logout are restricted to that user's sessions.
- Enabled forced RLS on `memberships`. A user can discover their own memberships across organizations; organization-wide membership reads and writes are restricted to the selected organization context.
- Preserved `/organizations/mine` discovery and partner onboarding/invitation workflows by setting trusted user/tenant context at their respective authorization boundaries.
- Enabled forced RLS on `refresh_sessions`, with owner-scoped inserts, updates, and deletes.
- Clear tenant, user, refresh-token, invitation, and provider-webhook settings both before a request uses a pooled database connection and when the dependency releases it.
- Added a PostgreSQL trigger rejecting UPDATE and DELETE on `audit_events`.
- Changed audit actor and organization foreign keys to RESTRICT so deleting a referenced user or organization cannot mutate an immutable audit row through ON DELETE SET NULL.
- Added PostgreSQL integration coverage for membership discovery, selected-tenant membership visibility, pre-auth refresh-token lookup, and audit immutability.

## Remaining

- Audit-event SELECT access is not yet protected by RLS. The table contains global authentication/security events and organization-attributed events; a separate access design is required before enabling it without breaking global event recording.
- Organization hierarchy authorization still needs dedicated integration coverage, including holding-to-partner provisioning and parent/child boundary cases.
- Run the complete test suite under the CI NOBYPASSRLS runtime role and remediate any compatibility failures.

## Security boundaries

The RLS policies rely on context values set by trusted backend code. These custom PostgreSQL settings are not an independent defense against a compromised application process or a database role that can issue arbitrary SQL and set those values. They are a database-level guard against unscoped queries and tenant-context mistakes. The audit trigger does not protect against privileged DBA/superuser changes or replace external tamper-evident retention.

This is incremental hardening, not a penetration test or production security certification.
