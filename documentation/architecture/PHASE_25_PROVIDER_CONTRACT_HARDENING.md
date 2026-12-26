# Phase 25 — Provider adapter contracts and webhook hardening

## Delivered controls

- A provider-attempt idempotency key is bound to its original payment intent. Reusing the same organization/provider key for another intent returns HTTP 409 instead of returning the unrelated prior attempt.
- Signed webhook event IDs remain unique per provider. A repeated ID with identical content is acknowledged as a duplicate; the same ID with changed content is rejected.
- A new webhook event cannot move an already terminal payment attempt into a conflicting terminal state.
- Webhook timestamp tolerance and maximum request-body size have explicit regression tests.
- The mock adapter contract is tested for pending status, deterministic mock QR payload format, unique references, and non-live capability status.
- MMPay and PromptPay adapters continue to fail closed until provider specifications, approved credentials, onboarding, and certification are supplied.

## Validation

Backend CI runs PostgreSQL migrations, backend tests, and the backend Docker build. Tests use the local mock adapter and signed synthetic webhook payloads; they do not call MMPay or PromptPay.

## Provider onboarding still required

For each live provider, obtain and review the official integration specification and contract, including:
- Authentication, signing algorithm, key rotation, request/response schemas, and IP/network requirements.
- Payment creation, QR/checkout semantics, expiry, cancellation, status inquiry, and idempotency behavior.
- Webhook event taxonomy, retries, event ordering, signature canonicalization, timestamp requirements, and reconciliation references.
- Settlement report formats, fees, settlement timing, refund/dispute behavior, and operational support escalation.
- Sandbox credentials and certification evidence, followed by production credentials stored in a secret manager.

Do not infer unverified transfer, cash-in, cash-out, refund, FX, or settlement capabilities. A successful payment webhook is not settlement and does not itself post accounting ledger entries.
