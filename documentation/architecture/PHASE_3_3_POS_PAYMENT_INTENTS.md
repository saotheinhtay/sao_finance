# POS Payment Intent Foundation — Phase 3.3

## API

Cashiers and branch managers with an active membership for the exact branch can create a POS payment intent:

POST /api/v1/organizations/{organization_id}/branches/{branch_id}/payment-intents

Request body:

```json
{
  "merchant_id": "merchant-uuid",
  "amount_minor": 12500,
  "currency": "MMK",
  "idempotency_key": "pos-order-2026-000001"
}
```

The amount is an integer in the currency's minor unit. Currency is explicitly MMK or THB; there is no implicit conversion. The idempotency key is unique within the partner organization. Repeating the same request returns the original intent; reusing the key for a different request returns HTTP 409.

New intents expire after 15 minutes and start in created status. Only active merchants assigned to the exact branch are accepted.

## Important financial boundary

Creating an intent does not debit a customer, credit a merchant, move funds, call a provider, or post a ledger entry. Provider submission, signed webhook processing, settlement, and ledger posting are separate later phases. The API does not let a cashier mark an intent succeeded.

The schema includes terminal states for the later provider workflow, but no public status mutation endpoint is exposed. Status changes must be implemented with verified provider events and audited state transitions.

## Operational next steps

1. Add an expiry worker and controlled cancellation.
2. Add provider adapter submission and status inquiry.
3. Add signed webhook ingestion with replay protection.
4. Reconcile provider settlement before any final ledger posting.
5. Test idempotency races and cross-tenant access using a real PostgreSQL CI service.
