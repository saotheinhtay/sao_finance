# Backend Development

## Requirements
- Python 3.12+
- PostgreSQL 16+
- Redis 7+ (reserved for background jobs and caching)

## Local setup

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r backend/requirements-dev.txt
cp .env.example .env       # Windows PowerShell: Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env` to your local PostgreSQL connection.

## Run the API

```bash
cd backend
uvicorn app.main:app --reload
```

- Health: http://localhost:8000/health
- Readiness (requires reachable PostgreSQL and Redis): http://localhost:8000/health/ready
- Liveness: http://localhost:8000/health/live
- Prometheus metrics: `/metrics` (disabled by default; enable only behind a trusted network and set `METRICS_TOKEN`)\n\n## Production observability\n\nSet `METRICS_ENABLED=true` and provide a high-entropy `METRICS_TOKEN` through the deployment secret manager. Scrapers must send `Authorization: Bearer <token>`. The endpoint returns 404 when disabled or when the token is missing/incorrect. Do not publish it to the public internet. Request logs are JSON and include a correlation ID (`X-Request-ID`), route template, method, status, and duration; request bodies, query strings, authorization headers, and cookies are deliberately excluded.\n\nPrometheus counters and histograms are process-local. For a multi-worker or multi-replica deployment, configure Prometheus Python client multiprocess mode or scrape each worker/replica separately and aggregate in Prometheus. Define alert thresholds against the actual service SLO and traffic baseline; this phase does not create an on-call paging integration.
- OpenAPI: http://localhost:8000/docs

## Docker development

From the repository root, copy `.env.example` to `.env`, then run:

```bash
docker compose up --build
```

The compose file starts PostgreSQL, Redis, and the API. The database credentials in the example are local-development-only and must never be reused in production.

## Migrations

Alembic is configured in `alembic.ini`. After adding SQLAlchemy models and importing them from `app.models`, create and apply migrations:

```bash
cd backend
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Do not use `Base.metadata.create_all()` in production. Schema changes must be versioned through reviewed migrations.

## Tests

```bash
cd backend
pytest
```
