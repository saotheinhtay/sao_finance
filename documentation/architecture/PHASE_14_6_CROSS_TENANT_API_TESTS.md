# Phase 14.6 — Cross-tenant API authorization tests

## Coverage added

The PostgreSQL integration tests now exercise authorization boundaries across the following tenant-owned API surfaces:

- Commercial commission rules and partner subscription reads.
- Settlement batch listing.
- Loyalty program listing.
- Invitation listing.
- Branch-scoped POS payment-intent listing.
- Provider-attempt creation using a payment-intent identifier belonging to another tenant.
- Journal-entry listing and reversal using a journal-entry identifier belonging to another tenant.

The tests use separate partner organizations and a user with access to only one partner. Object-ID substitution cases create records in the foreign partner and attempt to address them through the authorized partner's API scope.

## Expected behavior

- A user without a membership in the requested organization is denied with HTTP 403 for organization-level resources.
- A branch or object identifier that does not belong to the selected organization is not found within that tenant scope (HTTP 404).
- The tests run against PostgreSQL with forced row-level security and the non-superuser runtime role in backend CI.

## Verification boundary

The tests are committed to `develop`. The initial CI run for the first coverage commit failed at Python compilation because of an accidental literal escape at end-of-file. That syntax issue was corrected in commit `0a5136f`. Additional payment/provider/journal object-ID tests were added in commit `e4823d2`; their CI result must be checked before this phase is marked verified.

This is integration coverage, not a penetration test, external security audit, or proof against a compromised application process.
