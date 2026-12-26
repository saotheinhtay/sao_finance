# Phase 14.5 — Concurrency integrity tests

## Test coverage added

The PostgreSQL integration suite exercises three competing-request scenarios using independent HTTP requests dispatched concurrently:

1. **Invitation acceptance**
   - Two requests attempt to accept the same one-time invitation.
   - Expected: exactly one HTTP 200 and one HTTP 409.
   - Database assertion: exactly one membership exists for the invited user and scope.
   - The invitation row lock serializes acceptance.

2. **POS payment-intent idempotency**
   - Two requests submit the same organization-scoped idempotency key and identical request payload.
   - Expected: both requests return HTTP 201 and the same payment-intent ID.
   - Database assertion: exactly one payment intent exists for the key.
   - The unique constraint is the final concurrency guard; the losing request resolves to the committed winner.

3. **Settlement approval**
   - Two finance-authorized requests approve the same matched settlement batch concurrently.
   - Expected: both requests return the approved batch successfully.
   - Database assertions: one journal entry is linked to the batch, the batch is approved, and the payment attempt is settled once.
   - The batch row lock serializes approval and the settlement journal idempotency key provides a second guard.

## Verification status

- Test code is committed on `develop`.
- CI execution is pending; these tests must pass against PostgreSQL with the non-superuser `NOBYPASSRLS` runtime role before this milestone is considered verified.
- Concurrency tests are integration tests, not a substitute for production load testing or a distributed-systems review.

## Operational boundary

These tests exercise internal database state transitions only. They do not initiate live provider transactions or move customer funds.