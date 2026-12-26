# Phase 14.4 — Identity, audit-event, and tenant RLS review

Review date: 2026-12-27
Branch: develop

## Scope and method

Reviewed the identity models, authentication and authorization dependencies, tenant-context lifecycle, and PostgreSQL RLS migration. This is a source-level review; it is not a penetration test or an independent production database assessment.

## Current RLS coverage

Migration 0011 enables and forces RLS for tenant-owned operational tables: branches, members, merchants, payment intents, ledger accounts, journal entries, commission rules, organization subscriptions, settlement batches, loyalty programs, point transactions, and reward redemptions. It also protects payment attempts, journal lines, settlement lines, loyalty tiers, and reward definitions through tenant predicates or parent-row existence checks.

The current policy design relies on the session setting app.current_organization_id. The provider webhook exception is limited to payment_attempts and must remain reachable only after signature verification.

## Identity and audit findings

| Table | Current design | Review finding / required control |
|---|---|---|
| organizations | Global hierarchy; no RLS | Cross-tenant directory data is intentionally global. Every administrative query must be authorized against the parent holding or target organization. Add explicit authorization tests for every organization lookup and mutation. |
| users | Global login identity; no RLS | A user may belong to multiple organizations. Authentication must use user ID and active status; tenant business queries must not treat global user visibility as tenant authorization. Avoid exposing unrelated user profile data through directory endpoints. |
| memberships | Organization-scoped grants; no RLS | Critical defense-in-depth gap: ORM queries are scoped by user and organization, but PostgreSQL does not independently enforce tenant visibility. Add an authenticated-user context and a policy that permits only the user's own memberships plus the selected organization, with strict write checks. Preserve /organizations/mine behavior. |
| refresh_sessions | User-owned credentials; no RLS | Session lookups are filtered by token hash and, for logout, user ID. Add a user-scoped database policy only after setting a trusted app.current_user_id context for refresh, logout, and authentication flows. Never derive this setting from request input. |
| audit_events | Mixed global authentication events and organization events; no RLS | Audit events are append-oriented in application code but database immutability is not established by the reviewed model. Tenant audit reads need organization scoping; global authentication events need a separate restricted operational path. Do not add a simplistic organization-only policy that breaks registration/login audit writes. |

## Positive controls observed

- Tenant context is set by organization/branch authorization helpers before tenant-scoped operations.
- The database dependency clears organization and provider-webhook session settings before returning pooled connections.
- Business tables use FORCE ROW LEVEL SECURITY, so table owners are subject to policies unless they bypass RLS.
- The CI workflow creates a NOBYPASSRLS, non-superuser application role and runs migrations/tests against it.
- Membership role queries require active memberships and distinguish organization-level from branch-level grants.
- Audit events record actor, organization, action, resource type, and resource identifier where supplied.
- Refresh tokens are stored as SHA-256 hashes and rotated on refresh.

## Required remediation before production

1. Add trusted per-request app.current_user_id context after JWT validation and clear it with other session settings.
2. Add memberships RLS with policies that preserve self-service organization discovery while preventing reads/writes to another user's grants. Add tests for own memberships, another user's memberships, and cross-tenant writes.
3. Add refresh_sessions RLS keyed to app.current_user_id; verify login/refresh/logout flows and token rotation with the non-superuser role.
4. Separate tenant audit-event access from global authentication/security event access. Add append-only database enforcement for application roles and tests that UPDATE/DELETE are rejected.
5. Add organization hierarchy authorization tests for holding-level partner enumeration and partner-level branch/member operations.
6. Re-run the complete test suite under the NOBYPASSRLS role and perform an independent security review before production.

## Status

The source review is documented. The identified RLS gaps are not marked remediated by this review. Phase 14.4 remains open until the required policies and tests are implemented and CI passes.
