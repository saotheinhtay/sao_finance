# SAO Finance — Database Design

## Design rules
Use UUID primary keys, UTC timestamps, explicit currency codes, decimal/numeric monetary columns (never binary floating point), foreign keys, and appropriate unique constraints. Store provider raw payloads only with data minimization, access controls, and retention policies.

## Initial entities
- organizations
- branches
- users
- roles, permissions, user_role_assignments
- members, membership_tiers
- merchants
- merchant_plans, subscriptions
- partners, partner_agreements
- commission_rules
- payment_providers
- payment_transactions
- wallet_accounts (only where legally authorized)
- ledger_accounts, ledger_journals, ledger_entries
- settlements, reconciliation_records
- reward_accounts, reward_transactions
- audit_logs
- webhook_events, idempotency_records

## Tenant and relationship scope
Tenant-owned rows should include organization_id; operational rows may also include branch_id, merchant_id, member_id, and partner_id as appropriate. Define ownership and visibility rules for HQ, partner admins, branch managers, cashiers, auditors, and members.

## Money and ledger
- Represent amount as NUMERIC with currency_code (e.g. MMK or THB).
- Never sum unlike currencies without an explicit FX transaction and rate record.
- Every posted journal must balance: total debits equal total credits per currency.
- Posted journal entries are immutable. Correct mistakes using linked reversal journals.
- Separate provider clearing, merchant payable, partner payable, customer funds (if authorized), SAO revenue, fees, and operating expense accounts.
- Reconcile ledger postings to provider transaction and settlement references.

## Payment integrity
Use unique constraints for idempotency keys and provider transaction references within the relevant provider scope. Track state transitions and timestamps. Verify webhook signatures before processing; persist event identifiers to prevent replay. Use transactional outbox/inbox patterns for reliable asynchronous processing.

## Indexes and constraints
Index tenant scope, created_at, status, provider references, merchant/branch IDs, and settlement batch IDs. Add check constraints for positive amounts, valid currencies, and balanced journal posting through a controlled posting service.
