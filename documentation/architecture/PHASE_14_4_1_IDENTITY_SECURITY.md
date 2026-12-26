# Phase 14.4.1 — Identity context, RLS, audit access, and organization hierarchy

## Implemented

- Added `app.current_user_id`, populated only after access-token verification and active-user lookup, or after a presented refresh-token hash resolves to an active, unrevoked session.
- Added `app.current_refresh_token_hash` for pre-authentication refresh lookup. Before authentication, RLS exposes only the row matching the presented hash. After resolving the owner, refresh rotation and logout are restricted to that user's sessions.
- Enabled forced RLS on `memberships`. A user can discover their own memberships across organizations; other users' membership rows are visible only in the selected organization.
- Membership inserts, updates, and deletes are scoped to the selected organization. API authorization remains responsible for enforcing the actor's role before changing membership data.
- Enabled forced RLS on `refresh_sessions`, with owner-scoped inserts, updates, and deletes.
- Enabled forced RLS on `audit_events`. Tenant-attributed events are visible only in the selected organization; global authentication/security events are visible only to their actor. Inserts require the event actor to match the trusted user context and tenant-attributed events to match the selected organization. Actorless events are permitted only for provider webhook actions after signature verification, with a separate verified-webhook context flag.
- Kept audit rows append-only with a database trigger. Audit actor and organization foreign keys use RESTRICT so deleting referenced principals cannot rewrite audit history.
- Added a database hierarchy guard: a parent relationship may only connect a partner organization to a holding organization. A holding organization cannot itself have a parent.
- Cleared tenant, user, refresh-token, invitation, and provider-webhook settings before a request uses a pooled connection and when the dependency releases it.
- Added PostgreSQL integration tests for membership discovery, refresh-session isolation, audit visibility and write restrictions, audit immutability, and organization hierarchy boundaries.

## Remaining

- Expand cross-tenant API authorization integration tests to every tenant-owned resource and all write/approval routes.
- Add concurrency tests for invitation acceptance, POS idempotency, and settlement approval.
- Complete an independent security assessment and production database review.

## Security boundaries

The RLS policies rely on context values set by trusted backend code. Custom PostgreSQL settings are not an independent defense against a compromised application process or a database role able to issue arbitrary SQL and set those values. They are a database-level guard against unscoped queries and tenant-context mistakes. Audit triggers do not protect against privileged DBA/superuser changes or replace external tamper-evident retention.

This is incremental hardening, not a penetration test or production security certification.
