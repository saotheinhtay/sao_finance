# Phase 26 — Sensitive payment-operation rate limiting

## Delivered controls

- Payment-intent creation is limited per organization and authenticated user.
- Provider-attempt creation is limited per organization and authenticated user.
- Redis Lua performs increment and first-write expiry atomically, preventing concurrent requests from bypassing the counter initialization.
- Redis keys contain a SHA-256 digest of the identity rather than raw user or tenant identifiers.
- The fixed-window limit returns HTTP 429 with a bounded `Retry-After` value.
- Redis errors fail closed with HTTP 503; payment creation is not allowed to proceed when the limiter cannot enforce policy.
- Successful idempotent replays are returned before consuming a new operation quota.
- Limits are configurable through environment settings:
  - `PAYMENT_INTENT_RATE_LIMIT_PER_MINUTE` (default 60)
  - `PROVIDER_ATTEMPT_RATE_LIMIT_PER_MINUTE` (default 30)

## Scope and limitations

These limits protect authenticated create operations; they are not a complete abuse-prevention or DDoS system. They use a fixed 60-second window and can permit boundary bursts. They are per application identity, not global provider quotas. Webhook endpoints need provider-specific ingress controls and should not share end-user quotas. Deployments must use a shared, protected Redis service across API replicas.

Tune thresholds using measured legitimate POS traffic and operational monitoring. Do not increase limits merely to suppress 429 responses without reviewing abuse and provider constraints.

## Validation

Unit tests cover atomic Lua increment/expiry, hashed key construction, over-limit responses, retry metadata, invalid limits, and fail-closed Redis errors. CI must also run the PostgreSQL-backed API suite and backend container build.

This phase does not enable live MMPay or PromptPay calls and does not authorize custody, transfers, cash-in/cash-out, or stored value.
