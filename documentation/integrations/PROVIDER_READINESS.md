# External Provider Integrations — Deferred

## Current scope

MMPay and PromptPay are explicitly deferred and are not part of the current delivery milestone. Do not start provider-specific API, credential, webhook, sandbox, certification, or live-payment work. Use only the local mock provider for development and testing. This document is retained as a future reference, not an active implementation checklist.

## Capability registry

GET /api/v1/providers/capabilities returns the current provider capability matrix.

| Provider | Payment acceptance | Transfers | Cash-in | Cash-out | Live enabled |
|---|---|---|---|---|---|
| Mock | Available for local testing | No | No | No | No |
| MMPay | Unverified | Unverified | Unverified | Unverified | No |
| PromptPay | Unverified | Unverified | Unverified | Unverified | No |

A null capability means the platform has not verified support from the provider's current merchant/API documentation. It must not be interpreted as supported.

## Why live adapters remain gated

The repository contains a provider adapter contract and a local mock implementation. MMPay and PromptPay deliberately return a not-implemented response until the following are available:
- official merchant API specifications and version
- merchant onboarding approval and production credentials
- request signing and response verification rules
- idempotency and transaction status semantics
- settlement statements, fees, reversals, and refund rules
- written confirmation of supported services (payment acceptance, transfers, cash-in, cash-out)

No provider endpoint, signing algorithm, transaction fee, or cash movement capability is fabricated.

## Future release procedure (out of current scope)

1. Obtain the provider's official integration pack and merchant agreement.
2. Confirm legal authorization and licensed-provider responsibilities for the intended service.
3. Implement sandbox adapter and contract tests.
4. Validate signed webhook, duplicate event, timeout, reversal, settlement, and reconciliation behavior.
5. Complete provider certification and production credential issuance.
6. Enable the live capability flag only after sign-off and operational monitoring.

Until those steps are complete, use only the local mock provider for development and testing.
