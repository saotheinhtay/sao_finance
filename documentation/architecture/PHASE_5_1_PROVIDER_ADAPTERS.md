# Provider Adapter and Webhook Security — Phase 5.1

## Adapter boundary

SAO Finance defines a provider adapter protocol for creating a payment request. The registry currently supports a local mock adapter. MMPay and PromptPay are declared provider codes but deliberately return HTTP 501 until official API documentation, merchant onboarding, credentials, and provider-specific signature requirements are available.

Provider credentials and webhook secrets belong in deployment environment secrets or a secrets manager. They are not stored in the database or returned by APIs.

## Payment attempt API

POST /api/v1/organizations/{organization_id}/payment-intents/{intent_id}/attempts

The caller must hold an active cashier or branch-manager membership for the payment intent's exact branch. The provider attempt uses a tenant/provider-scoped idempotency key. Only one pending attempt is allowed for a payment intent; a failed attempt may be retried with a new key. The mock adapter returns a test QR payload and does not contact a bank or payment network.

## Signed webhooks

POST /api/v1/webhooks/providers/{provider_code}

Headers:
- X-Provider-Timestamp: Unix timestamp in seconds.
- X-Provider-Signature: hex HMAC-SHA256 digest (optionally prefixed with sha256=).

Signature input:

    HMAC_SHA256(secret, timestamp + "." + raw_request_body)

The API rejects unconfigured providers, payloads over 1 MB, timestamps outside the configured tolerance (default 300 seconds), and invalid signatures. Provider/event IDs are unique. Repeated events with identical content are acknowledged as duplicates; reuse of an event ID with different content is rejected.

Configure MOCK_WEBHOOK_SECRET, MMPAY_WEBHOOK_SECRET, and PROMPTPAY_WEBHOOK_SECRET only in the runtime secret store. The mock secret is intentionally unset by default.

## Payment status is not settlement

A verified webhook may move a payment attempt and payment intent to succeeded or failed. A succeeded provider payment is not a settled transaction and does not post a journal entry. Settlement evidence, reconciliation, and approved ledger posting remain separate controls.

## Provider-specific work blocked on external prerequisites

The code intentionally does not guess MMPay or PromptPay API endpoints, payloads, signing algorithms, certificate requirements, refund behavior, or settlement semantics. Those require official provider integration specifications and a provisioned merchant account. Until those are available, only the mock adapter can create payment attempts.
