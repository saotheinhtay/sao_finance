# Merchant Onboarding — Phase 3.2

Merchant records are scoped to a partner organization and one of its branches. The API verifies that the selected branch is active and belongs to the authenticated partner tenant.

## Endpoints

| Method | Endpoint | Authorization |
|---|---|---|
| POST | /api/v1/organizations/{organization_id}/merchants | Partner admin |
| GET | /api/v1/organizations/{organization_id}/merchants | Partner admin |

The list endpoint supports optional branch_id, limit (1–100), and offset parameters. New merchant records start in pending status. Activation/approval is intentionally not implicit in onboarding and will be implemented as a separately audited workflow.

## Data boundary

Merchant profiles contain business identity and contact information only. They do not contain settlement balances, customer funds, payment credentials, or provider secrets. Merchant codes are unique within a branch. Every successful onboarding action writes an audit event.

## Migration

From backend/, apply Alembic revision 0004_merchants using alembic upgrade head after reviewing the complete migration chain and backing up the target database.
