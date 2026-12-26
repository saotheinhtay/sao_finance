# SAO Finance — API Specification (Initial Outline)

Base path: `/api/v1`. JSON over HTTPS. Publish the generated OpenAPI schema from FastAPI.

## Identity
- POST /auth/register
- POST /auth/login
- POST /auth/refresh
- POST /auth/logout
- GET /users/me

## Organizations and access
- GET/POST /organizations
- GET/POST /organizations/{organization_id}/branches
- GET/POST /roles
- POST /users/{user_id}/role-assignments

## Members
- POST /members/register
- GET /members/me
- GET /members/me/rewards
- GET /members/me/transactions

## Merchants and POS
- GET/POST /merchants
- GET/PATCH /merchants/{merchant_id}
- GET/POST /merchants/{merchant_id}/branches
- GET /merchants/{merchant_id}/subscriptions
- POST /pos/payment-intents

## Partners and commercial rules
- GET/POST /partners
- GET/POST /partners/{partner_id}/agreements
- GET/POST /commission-rules
- GET /commissions
- GET /settlements

## Payments
- POST /payments
- GET /payments/{payment_id}
- POST /payments/{payment_id}/refunds
- POST /webhooks/{provider_key}

## Ledger and reconciliation
- GET /ledger/accounts
- GET /ledger/journals
- POST /ledger/journals (restricted internal posting service)
- GET /reconciliation/batches
- POST /reconciliation/batches/{batch_id}/match

## API requirements
- Require authentication and tenant authorization except for explicitly public endpoints.
- Require idempotency keys for payment creation and other retryable financial commands.
- Return stable error codes and correlation IDs.
- Validate amount, currency, merchant status, limits, and provider eligibility.
- Never expose secrets, raw credentials, or unrestricted ledger mutation endpoints.
- Webhook endpoints must verify provider signatures and replay protection before accepting events.
- Exact request/response schemas must be derived from actual provider contracts, not assumptions.
