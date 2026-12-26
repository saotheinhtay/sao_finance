# Organization Invitations — Phase 13.1

## Create an invitation

POST /api/v1/organizations/{organization_id}/invitations

Partner admins may invite only:
- branch_manager (branch required)
- cashier (branch required)
- member (organization-scoped; no branch)

The API creates a cryptographically random, one-time token, stores only its SHA-256 hash, and returns the raw token once with a seven-day expiry. The response explicitly indicates manual secure delivery is required. No email delivery service is configured in this repository.

## Accept an invitation

The invited person must first register and sign in using the exact invited email address, then call:

POST /api/v1/organizations/{organization_id}/invitations/accept

The API validates token hash, expiry, revocation/acceptance state, email match, and branch scope. Acceptance creates the constrained membership and closes the invitation. A member invitation also provisions an organization Member profile. Replays are rejected.

## List and revoke

- GET /api/v1/organizations/{organization_id}/invitations
- POST /api/v1/organizations/{organization_id}/invitations/{invitation_id}/revoke

Invitation records are tenant-scoped by forced PostgreSQL RLS. Membership uniqueness is enforced with partial unique indexes for organization-level (NULL branch) and branch-level grants.

## Security boundary

Partner admins cannot invite partner admins, finance directors, auditors, or super-admins. Privileged roles must be granted through controlled holding-company administration. Raw invitation tokens must be delivered through an approved secure channel and never written to logs.

The React dashboard exposes the invitation directory and create-invitation form for partner admins. The one-time raw token is displayed once in the current view and can be copied for secure manual delivery.
