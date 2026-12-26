# Member Profiles — Phase 3.1

SAO Finance separates a login identity from a partner-specific membership profile:

- A User is the global authentication identity.
- A Member is a profile scoped to one partner organization.
- A Membership grants authorization within that organization.
- The member profile is not a wallet, deposit account, stored-value balance, or evidence that the platform may hold customer funds.

## Current API

All endpoints require a valid bearer access token.

| Method | Endpoint | Authorization |
|---|---|---|
| POST | /api/v1/organizations/{organization_id}/members | Partner admin at that organization |
| GET | /api/v1/organizations/{organization_id}/members?limit=50&offset=0 | Partner admin at that organization |

Enrollment accepts an existing active user, a partner-unique member number, and an optional phone number. It creates the Member profile and organization-level MEMBER membership in one transaction and writes an audit event. Duplicate user enrollment or member numbers return HTTP 409.

The directory is tenant-filtered and paginated (1–100 records per request). It does not expose another partner's member records.

## Migration

Apply migration 0002_member_profiles after 0001_identity_tenancy:

    cd backend
    alembic upgrade head

Do not apply migrations to production without backup, review, and a tested rollback/recovery plan.

## Deliberate exclusions

This phase does not create monetary balances, reward points, KYC decisions, payment credentials, or customer-fund custody. Rewards and money ledgers will be separate bounded contexts with separate controls and regulatory review.
