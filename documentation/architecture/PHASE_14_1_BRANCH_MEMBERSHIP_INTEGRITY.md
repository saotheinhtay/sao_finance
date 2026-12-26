# Phase 14.1 — Database-enforced branch membership integrity

## Risk addressed

A membership stores both an `organization_id` and an optional `branch_id`. Application validation alone is insufficient: a direct SQL write, future API regression, or background task bug could pair a membership for Partner A with a branch owned by Partner B.

## Change

- Add a unique key on `branches(id, organization_id)` so PostgreSQL can reference the pair.
- Replace the simple membership-to-branch foreign key with a composite foreign key from `memberships(branch_id, organization_id)` to `branches(id, organization_id)`.
- Keep `branch_id` nullable for organization-level memberships. PostgreSQL's composite foreign key is not checked when the optional branch key is NULL.
- Preserve the partial unique indexes that enforce one organization-level membership and one membership per branch scope.

This is defense in depth. API authorization and forced row-level security remain required.

## Migration

Revision `0014_membership_branch_tenant_fk` follows `0013_invitations`. Apply with:

```bash
docker compose exec api alembic upgrade head
```

## Verification

The PostgreSQL integration tests attempt to attach a branch from Partner B to a membership in Partner A and expect a database integrity violation. A valid same-organization branch membership must remain permitted.

Run the test suite against PostgreSQL using the non-superuser application role, as in backend CI. SQLite is not an equivalent substitute for this constraint and RLS behavior.
