# Phase 14.2 — Cross-tenant API authorization tests

## Scope

This phase adds PostgreSQL-backed integration tests around the authorization helpers and tenant-owned API directories.

Coverage includes:

- A partner administrator can resolve their own organization-level grant but receives HTTP 403 for another partner tenant.
- A branch cashier can resolve an active branch grant in their partner but receives HTTP 404 when a branch identifier is presented under a different tenant.
- A branch-only cashier cannot use an organization-level partner-admin member directory.
- A user belonging to Partner A cannot list Partner B members, merchants, or ledger accounts.

## Security behavior

Organization-level and branch-level permissions are intentionally distinct. A branch membership does not imply partner-wide administration. Foreign tenant resource identifiers are not disclosed: branch resolution returns not-found, while missing organization-level authorization returns forbidden.

The tests use SessionLocal against the CI PostgreSQL database and explicitly set tenant context before tenant-owned operations. This exercises real database policies and constraints rather than relying only on mocked SQL expressions.

## Verification boundary

GitHub Actions is the execution authority for these integration tests. A passing CI run confirms the configured CI database role and test path, not a full independent penetration test or production deployment assessment. Additional endpoint coverage and RLS policy review remain in Phase 14.
