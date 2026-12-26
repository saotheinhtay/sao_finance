# Phase 2 — Identity and Multi-Tenancy Foundation

## Delivered
- UUID-backed users, organizations, branches, memberships, refresh sessions, and audit-event models.
- Organization types: holding and partner.
- Scoped membership roles: super admin, finance director, auditor, partner admin, branch manager, cashier, and member.
- Email/password registration and login using Argon2 password hashing.
- Short-lived signed JWT access tokens and opaque, hashed, rotating refresh tokens.
- Logout revokes the supplied refresh session.
- Authenticated `/api/v1/auth/me` and `/api/v1/organizations/mine` endpoints.
- Initial Alembic migration for the identity and tenancy schema.
- Basic security helper tests.

## API endpoints
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout` (requires bearer access token)
- `GET /api/v1/auth/me`
- `GET /api/v1/organizations/mine`

## Important security boundaries
- Public registration creates an unprivileged user only. It does not create a holding company, partner, branch, or privileged membership.
- A user receives organization access only through an explicit active membership.
- The organization listing endpoint returns only memberships belonging to the authenticated user.
- Role values are scoped to a membership, not treated as global user privileges.
- Refresh tokens are stored as SHA-256 hashes and rotated on use.
- Audit events are written for registration, login, refresh, and logout.

## Remaining before production
- Implement invitation/approval workflows for organization membership and partner onboarding.
- Add organization/branch administration endpoints with role and hierarchy checks.
- Add comprehensive per-resource tenant isolation and negative authorization tests.
- Add rate limiting, email verification, password reset, MFA, session/device management, and security monitoring.
- Consider PostgreSQL row-level security as defense in depth after service-layer authorization is complete.
- Configure a high-entropy production `SECRET_KEY`; the development default must never be used in production.
- Validate refresh-token reuse detection and operational session revocation policy.
- Review privacy, data retention, and applicable financial-services obligations.

## Migration and verification
Run from `backend/`:
```bash
alembic upgrade head
pytest
```
The repository changes have not been executed in a provisioned runtime in this development session. CI/runtime verification is still required; do not treat this phase as production-ready.

## Phase 2.2 — Organization administration and authorization

Added on `develop`:
- Holding-level super-admin authorization to create partner organizations.
- Partner creation provisions an initial partner-admin membership for an existing user.
- Partner-admin-only branch creation and branch listing.
- Partner-admin membership assignment for operational roles only; partner admins cannot grant partner-admin or holding-level roles.
- Branch managers and cashiers must be assigned to a branch belonging to the same partner.
- Membership and branch administration writes create audit events.
- Shared organization-role authorization helper checks active organization-level membership.

Authorization is deny-by-default for these endpoints. Organization identifiers in URLs are never treated as proof of access; the authenticated user's membership is checked against the requested organization.

## Bootstrap requirement

The first holding organization and its first super-admin must be provisioned through a controlled, one-time operator procedure or reviewed database seed. Public registration intentionally cannot create privileged roles. Do not expose an unauthenticated "make me admin" endpoint.

## Verification caveat

Unit tests for the authorization helper have been added, but the repository has not been run against PostgreSQL or in CI during this change. Review the migration and execute the full test suite before using this in an environment with real users or financial data.
