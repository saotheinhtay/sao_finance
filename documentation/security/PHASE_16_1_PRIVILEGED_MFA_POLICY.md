# Phase 16.1 — Privileged-role MFA policy

Status: policy decision recorded; enforcement implementation is the next engineering task.

## Policy decision

Require a verified second factor for every active organization membership with any of these roles:

- `super_admin`
- `finance_director`
- `auditor`
- `partner_admin`
- `branch_manager`
- `cashier`

The `member` role is not privileged for this policy and remains eligible for password-only authentication unless an organization-level policy later requires MFA.

A user with multiple memberships is subject to the strictest applicable policy. If any active membership has a privileged role, the account must complete MFA before receiving normal application access.

## Required enforcement behavior

1. A password-valid privileged user without MFA must receive a short-lived, purpose-bound enrollment challenge, not access or refresh tokens.
2. The enrollment challenge may access only the MFA setup and confirmation endpoints. It must not authorize tenant, financial, provider, settlement, ledger, or administrative APIs.
3. Enrollment confirmation must verify a fresh TOTP, enable MFA, create one-time recovery codes, and consume the enrollment challenge atomically.
4. After enrollment, all login and refresh paths must require the second factor as appropriate. No password-only fallback is permitted.
5. If an existing MFA-enabled user is later assigned a privileged role, the next authenticated request and token refresh must enforce the policy. Prefer revoking existing refresh sessions at role-change time.
6. If a user's last privileged membership is removed, the user may continue with MFA enabled; do not silently disable MFA or delete recovery material.
7. The MFA setup challenge must be short-lived, one-time, rate-limited, and stored/consumed with replay protection.
8. A failed or abandoned enrollment must not create a usable application session.

## Implementation requirements

- Centralize role detection in a service/query, rather than duplicating role lists in route handlers.
- Enforce the policy at token issuance and authorization boundaries, not only in the React UI.
- Cover mixed-role users, role changes, expired/replayed enrollment challenges, refresh attempts, and cross-tenant memberships with PostgreSQL integration tests under the runtime database role.
- Keep recovery codes single-use and hashed; keep TOTP secrets encrypted with the dedicated MFA key.
- Audit policy-triggered enrollment, success, failure, and privileged role changes without logging secrets or one-time codes.

## Rollout

Do not deploy enforcement until the restricted enrollment-challenge flow and all backend authorization tests pass. For existing staff accounts, provide an announced enrollment window and support process before enforcing the policy in production.

## Scope boundary

This policy does not establish production authorization for money movement. Provider certification, legal/compliance approval, independent security assessment, and operational controls remain separate release gates.
