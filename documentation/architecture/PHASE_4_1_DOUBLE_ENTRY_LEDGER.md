# Double-Entry Ledger — Phase 4.1

## Accounting model

- Ledger accounts belong to one organization and one currency.
- Supported currencies are MMK and THB. An entry cannot mix currencies.
- Amounts are positive integer minor units; floating-point values are not used.
- Each posted journal entry has at least two lines, positive debit and credit totals, and equal totals.
- Every line has exactly one positive side (debit or credit).
- Account IDs are resolved only within the authenticated organization and must be active.
- Every posting requires an organization-scoped idempotency key and stores a SHA-256 request fingerprint.

## API

| Method | Endpoint |
|---|---|
| POST | /api/v1/organizations/{organization_id}/ledger/accounts |
| GET | /api/v1/organizations/{organization_id}/ledger/accounts |
| POST | /api/v1/organizations/{organization_id}/ledger/journal-entries |
| GET | /api/v1/organizations/{organization_id}/ledger/journal-entries |
| POST | /api/v1/organizations/{organization_id}/ledger/journal-entries/{entry_id}/reverse |

Finance access is limited to organization-level super-admin, finance-director, and partner-admin memberships.

## Immutability and balancing

PostgreSQL triggers reject UPDATE and DELETE on journal entries and lines. A correction is a new reversal entry with debit and credit sides swapped; original rows are never edited. Deferred constraint triggers validate that each inserted entry has at least two lines and equal positive debit/credit totals at transaction commit. Application validation provides earlier, clearer errors; database constraints remain the final guard.

## Financial boundary

Ledger postings are accounting records, not proof that funds have settled. The future provider integration must verify provider transaction status and settlement evidence before posting payment-related journals. No provider integration is performed by this phase.

## Migration

Revision 0006_ledger follows 0005_payment_intents. CI applies the migration chain against PostgreSQL before running tests.
