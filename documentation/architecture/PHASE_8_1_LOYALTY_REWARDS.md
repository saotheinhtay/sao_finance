# Loyalty and Rewards — Phase 8.1

## Program model

A partner may configure one loyalty program per currency. It defines points earned per major currency unit. Currency conversion is explicit: MMK has 1 minor unit per major unit; THB has 100 satang per baht.

Members are linked to partner-specific Member profiles. Points are an append-only, non-cash points ledger; the displayed balance is calculated from signed point transactions. Point transactions cannot be updated or deleted in PostgreSQL. Points cannot be transferred, withdrawn, exchanged for cash, or treated as a customer deposit.

## Earn timing

Points are earned only when a finance user approves a fully matched provider settlement batch. A settled payment intent with an active member profile earns points under the active program for the transaction currency. Unsettled provider success events do not earn points.

## Tiers

Partner admins can define lifetime-earned point thresholds and associated discount basis points. The member profile endpoint reports the current tier. Tier discounts are informational in this phase; automatic tier discount application at checkout is still future work.

## Rewards and voucher redemption

Partner admins define rewards with a points cost and a discount rate/cap. Members can:
- GET /api/v1/organizations/{organization_id}/loyalty/me
- POST /api/v1/organizations/{organization_id}/loyalty/redemptions

Redemption debits points through a negative immutable point transaction and issues a unique, 30-day voucher. Cashiers and branch managers apply vouchers before payment submission:

POST /api/v1/organizations/{organization_id}/branches/{branch_id}/loyalty/vouchers/{voucher_code}/redeem

The voucher must belong to the same member attached to the payment intent. The API computes the discount from the intent subtotal, applies the reward cap, records the discount, and reduces the amount sent to the provider. One voucher can be applied to one payment intent only.

## Boundaries and remaining work

- Rewards are discounts, not cash or stored value.
- Points are earned on settled net payment amount, after any voucher discount.
- Point expiration, manual adjustments, tier-based checkout discount automation, lucky draws, and reward analytics remain future work.
- The current implementation does not provide cash-out, point transfer, or any redeemable monetary balance.
