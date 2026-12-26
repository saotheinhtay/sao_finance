# Settlement and Reconciliation — Phase 7.1

## Statement import

POST /api/v1/organizations/{organization_id}/settlements/batches

A finance director or holding super-admin imports a provider statement batch with:
- provider code
- unique provider statement reference
- statement currency and timezone-aware statement date
- provider references and integer amount_minor values

The API rejects duplicate references within the statement. It matches each line only to a payment attempt in the same partner tenant and provider whose payment status is succeeded. Amount and currency must match the original payment intent exactly. Unmatched or mismatched lines place the batch in exception status.

GET /api/v1/organizations/{organization_id}/settlements/batches lists tenant-scoped batches.

## Dual-control approval

POST /api/v1/organizations/{organization_id}/settlements/batches/{batch_id}/approve

Only a finance director or holding super-admin may approve a fully matched batch. The user who imported the batch cannot approve it. Approval requires:
- an asset ledger account for bank cash
- a liability ledger account for merchant payable
- both accounts active, in the same partner tenant, and in the statement currency

The approval transaction creates a balanced journal entry (debit bank cash, credit merchant payable), links it to the batch, marks provider attempts settled, and records an audit event. These writes share one database transaction. The journal is idempotent per batch.

## Financial interpretation

The journal recognizes cash received and the corresponding amount owed to merchants. Provider payment success alone does not create this settlement journal. No implicit FX is performed. Provider fees and partner commission allocation are separate commercial/accounting events and are not deducted from the gross merchant payable in this phase.

## Current limitations

- Statement import currently accepts structured JSON, not CSV or bank-specific files.
- Provider-specific settlement statement formats and signature rules are not guessed.
- Exception lines are read-only in this phase; correct the source statement and import a corrected, uniquely referenced batch.
- Refunds, partial settlement, reserves, chargebacks, and payout workflows remain separate later work.
