# Phase 23 — Production deployment hardening

## Deployment model

The development Compose file remains convenient for local work. Production uses the additional overlay:

    cp .env.production.example .env
    # Edit .env and replace every placeholder with unique, real values.
    docker compose version
    docker compose -f docker-compose.yml -f docker-compose.production.yml config
    docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build

Use Docker Compose v2.24 or newer for the `!reset` and `!override` merge tags.

The production overlay:
- Removes host-published PostgreSQL and Redis ports.
- Binds the API and frontend only to loopback, for a TLS reverse proxy on the host.
- Makes the API container filesystem read-only, provides a bounded temporary filesystem, drops Linux capabilities, and enables `no-new-privileges`.
- Retains the non-root API and unprivileged Nginx frontend images.
- Applies bounded Docker log-file rotation.
- Requires production credentials and public URL/CORS settings through environment interpolation.

Configure a host-managed reverse proxy (for example, Nginx or Caddy) with valid TLS certificates. Route the public application hostname to `127.0.0.1:8080` and `/api/v1/` to `127.0.0.1:8000`. Do not expose either upstream port directly to the public internet. Configure proxy request-size, timeout, TLS, and trusted-proxy policies deliberately.

## Generate secrets

Generate separate database passwords containing URL-safe hexadecimal characters:

    python -c "import secrets; print(secrets.token_hex(32))"

Use one value for `POSTGRES_PASSWORD` and a different value for `SAO_APP_PASSWORD`. The migration/admin password and the runtime API password must never be identical.

Generate the JWT signing key:

    python -c "import secrets; print(secrets.token_urlsafe(48))"

Generate the Fernet key used to encrypt TOTP secrets:

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Store all secrets in a secret manager or a root/operator-readable `.env` file with restrictive filesystem permissions. Never commit `.env`, production secrets, database dumps, or encryption passphrases. Restrict access to backup encryption keys separately from the backup storage account.

The database initialization SQL reads `SAO_APP_PASSWORD` from the database container environment and safely passes it as a psql variable; it no longer embeds the runtime password in the SQL source. The initialization script only runs when PostgreSQL initializes a fresh data directory. Changing Compose environment values does not rotate passwords in an existing database volume: perform an approved SQL `ALTER ROLE` rotation, update the secret store, and roll services in a coordinated maintenance window.

## Required production settings

The API validates these requirements at startup when `APP_ENV=production`:
- A unique `SECRET_KEY` with at least 32 characters.
- A valid Fernet `MFA_ENCRYPTION_KEY`.
- HTTPS-only `CORS_ORIGINS` without wildcard origins.
- An HTTPS `FRONTEND_BASE_URL`.
- SMTP host and sender address for account activation, password recovery, and security notifications.
- If Prometheus metrics are enabled, a token with at least 32 characters.

The Compose overlay requires separate PostgreSQL administrator/runtime passwords, SMTP configuration, frontend/API URLs, JWT key, MFA encryption key, and explicit CORS origin. Keep `METRICS_ENABLED=false` unless the metrics endpoint is required and network-restricted. If enabled, set a high-entropy `METRICS_TOKEN` and restrict scraping to trusted infrastructure.

## Database role and initialization

The `sao` role is the migration/database administration identity. The `sao_app` role is the least-privileged runtime identity and has no superuser, role-creation, database-creation, replication, or RLS-bypass attributes. The application uses the runtime DSN for normal requests and the migration DSN only for schema migrations.

Use the production overlay on a new PostgreSQL volume for initial deployment. For an existing database, do not delete its volume to force initialization; review the role state and perform controlled credential rotation and grants.

## Deployment checks

Before accepting traffic:
1. Confirm the public hostname has a valid TLS certificate and redirects HTTP to HTTPS.
2. Confirm PostgreSQL and Redis are not published on host interfaces.
3. Confirm only loopback-bound API/frontend upstream ports are listening.
4. Verify API readiness, frontend health, database connectivity, Redis connectivity, and current Alembic revision.
5. Confirm privileged users complete MFA enrollment and SMTP delivery works against the real provider.
6. Verify webhook secrets and provider signature validation in the provider's test environment.
7. Verify backup creation, checksum validation, isolated restore, offsite copy retrieval, and recovery-key access.
8. Verify logs and metrics do not expose credentials, tokens, query strings, or payment payloads.
9. Confirm firewall rules, host patching, Docker daemon access, SSH access, TLS renewal, and log retention.

## Limitations and production gates

- The overlay binds services to loopback; it does not install or configure the host TLS reverse proxy, firewall, DNS, certificates, or cloud security groups.
- The sample environment file contains placeholders only. It is not deployable until every placeholder is replaced.
- Docker Compose environment interpolation may expose values to privileged host administrators and Docker daemon users. Prefer an external secret manager or protected secret files for production operations.
- PostgreSQL role passwords are initialized once per fresh data directory; environment changes alone do not rotate an existing database role.
- No production infrastructure, SMTP account, MMPay/PromptPay credentials, domain, or cloud account has been configured or tested by CI.
- This phase does not authorize custody, stored value, transfers, FX, cash-in, cash-out, or live payment processing. Obtain applicable legal authorization and licensed-provider approval before enabling money movement.
