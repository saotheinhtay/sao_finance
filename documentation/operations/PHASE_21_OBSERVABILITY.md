# Phase 21 — Production monitoring and observability

## Delivered

- JSON-formatted request logs with timestamp, severity, logger, event, correlation ID, HTTP method, route template, status, and duration.
- Every API response receives an `X-Request-ID` header. Caller-supplied IDs are accepted only when UUID-shaped; otherwise the API generates a new UUID.
- Prometheus request counter `sao_http_requests_total` with low-cardinality labels (method, route template, status).
- Prometheus latency histogram `sao_http_request_duration_seconds` with method and route-template labels.
- `/health/live` is an explicit liveness endpoint. `/health/ready` checks PostgreSQL and Redis.
- `/metrics` is disabled by default. When enabled, it requires an exact bearer token and returns 404 if disabled, missing a configured token, or supplied an incorrect token.

## Configuration

Set these values through the runtime environment or secret manager:

- `METRICS_ENABLED=true`
- `METRICS_TOKEN=<high-entropy-secret>`

The scraper must send `Authorization: Bearer <high-entropy-secret>`. Restrict network access to the scraper and never expose this endpoint publicly. Keep the token out of source control, logs, and dashboards.

## Logging privacy

The request logger deliberately omits query strings, request bodies, authorization headers, cookies, and raw client IP addresses. Use the response `X-Request-ID` to correlate client reports with server logs. Exception stack traces are included for server-side diagnosis; ensure log storage is access-controlled and retention-limited.

## Scaling limitations

Prometheus counters and histograms are process-local. For multi-worker or multi-replica deployment, configure the Prometheus Python client multiprocess mode or scrape each worker/replica separately and aggregate in Prometheus. Do not assume a single scrape of one worker represents the entire service.

## Operational alerting

This phase exposes the instrumentation needed for monitoring but does not yet provision Prometheus, Grafana, Alertmanager, external error tracking, or on-call paging. Define service-level objectives and alert thresholds from observed production traffic and agreed availability/latency targets before enabling paging.

## Verification

CI validates Python compilation, PostgreSQL migrations and tests, and the backend container build. Frontend source is unchanged in this phase. Metrics scraping and log ingestion should be verified in the target deployment environment after secrets and network policy are configured.
