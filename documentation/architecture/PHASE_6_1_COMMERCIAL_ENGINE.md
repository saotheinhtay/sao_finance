# Commercial Engine — Phase 6.1

## Subscription model

Subscription plans are global catalog records created by a holding super-admin. Each plan has a currency, monthly fee in integer minor units, optional branch/merchant limits, and a feature-entitlement JSON document.

A partner organization may have one open subscription. A free plan activates immediately; a paid plan starts pending until a future billing workflow confirms payment. This phase does not charge a card, call a payment provider, or mark a paid subscription active based on a client request.

Endpoints:
- POST /api/v1/organizations/{holding_id}/commercial/plans
- GET /api/v1/organizations/{partner_id}/commercial/plans
- POST /api/v1/organizations/{partner_id}/commercial/subscription
- GET /api/v1/organizations/{partner_id}/commercial/subscription

Partner subscription creation checks the current branch and active-merchant counts against plan limits. Future branch/merchant provisioning must also enforce the active subscription limits.

## Commission rules

Rules are scoped to a partner organization, service code, currency, and version. Effective timestamps must be timezone-aware and the end timestamp must be later than the start timestamp. Rules are retained as versions rather than overwritten.

Endpoints:
- POST /api/v1/organizations/{partner_id}/commercial/commission-rules
- GET /api/v1/organizations/{partner_id}/commercial/commission-rules
- POST /api/v1/organizations/{partner_id}/commercial/fee-quotes

## Hybrid fee calculation

All values are integer minor units. Basis points use 10,000 = 100%.

- Merchant fee = transaction amount × merchant basis points + merchant fixed fee.
- Customer fee = transaction amount × customer basis points + customer fixed fee. Defaults are zero.
- Partner commission = merchant fee × partner share basis points + partner fixed commission.
- Platform gross revenue = merchant fee + customer fee − partner commission.
- Estimated net margin = platform gross revenue − estimated provider cost.

The quote rejects partner commission greater than total fees collected. A negative estimated margin is returned as a warning rather than hidden. Quotes are estimates and are not posted to the ledger.

## Financial and legal boundary

A paid subscription remains pending until a future verified billing/settlement workflow activates it. No customer fee is charged by default. Any customer-facing fee requires an approved product, partner agreement, provider capability, and legal review. This phase does not hold customer funds or provide an unlicensed wallet/payment service.
