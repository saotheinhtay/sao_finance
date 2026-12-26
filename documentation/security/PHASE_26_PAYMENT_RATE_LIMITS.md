# Phase 26 — Payment operation rate limiting

## Delivered controls

New payment operations are rate-limited per organization and authenticated user:
- POS payment-intent creation: default 60 new intents per rolling fixed 60-second window.
- Provider-attempt creation: default 30 new attempts per fixed 60-second window.

Limits are configurable through:
- `PAYMENT_INTENT_RATE_LIMIT_PER_MINUTE`
- `PROVIDER_ATTEMPT_RATE_LIMIT_PER_MINUTE`

The Redis counter increment and first-request expiry are performed in one Lua script to avoid a race between INCR and EXPIRE. Redis keys contain a SHA-256 digest of the organization/user identity rather than raw identifiers.

When a limit is exceeded, the API returns HTTP 429 with a `Retry-After` header. If Redis is unavailable, the operation fails closed with HTTP 503 rather than bypassing the control.

Idempotent retries for an already-created payment intent or provider attempt return the existing resource before consuming a new-operation allowance. A reused idempotency key with a different request remains a conflict.

## Validation

Unit tests cover allowed requests, threshold rejection, Retry-After, hashed identity keys, invalid limits, and Redis-unavailable behavior. Backend CI also runs the PostgreSQL-backed payment-intent/provider-attempt integration tests.

## Operational tuning

The default values are conservative software defaults, not approved transaction-volume limits. Before production:
- Tune per-user limits using observed legitimate cashier traffic and business hours.
- Consider a second organization-wide ceiling and network-level abuse controls.
- Monitor HTTP 429 and 503 rates without logging raw identities or payment payloads.
- Confirm Redis availability, memory policy, and failover behavior.
- Define an incident override process with auditability; do not silently disable limits.

These controls reduce automated abuse but do not replace authorization, idempotency, fraud monitoring, provider-side limits, or transaction reconciliation.
