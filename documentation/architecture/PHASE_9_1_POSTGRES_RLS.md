# PostgreSQL Tenant Isolation — Phase 9.1

## Database roles

The runtime API must not connect as a PostgreSQL superuser, database owner, or role with BYPASSRLS. Local Docker setup creates:
- `sao`: privileged database owner used by Alembic migrations.
- `sao_app`: non-superuser, NOBYPASSRLS runtime role with only schema/table/sequence/function privileges required by the application.

`DATABASE_URL` is the runtime connection. `MIGRATION_DATABASE_URL` is used only by Alembic. Production must provision equivalent separate roles and credentials through a secret manager.

## Tenant context lifecycle

Before organization or branch authorization queries, the API sets the transaction's database session context:

    app.current_organization_id

The authorization helper still verifies the authenticated user's active membership and requested role. The context is a defense-in-depth database filter, not a replacement for application authorization.

The database dependency clears both tenant and provider-webhook context before returning a connection to the pool. Provider webhook lookup is a narrowly scoped exception: only after HMAC and timestamp verification does the webhook handler enable `app.provider_webhook_mode` to locate a provider reference. Once the attempt is found, it switches back to the attempt's tenant context and disables webhook lookup mode.

## RLS coverage

Forced row-level security policies protect:
- branches, members, merchants, and payment intents
- ledger accounts, journal entries, and journal lines
- payment attempts (with the signed-webhook lookup exception)
- commission rules and organization subscriptions
- settlement batches and settlement lines
- organization invitations
- loyalty programs, tiers, rewards, point transactions, and reward redemptions

Tables without a direct organization column use an RLS policy through their parent tenant-owned row (journal lines, settlement lines, loyalty tiers, and reward definitions).

Identity/authentication tables and the global provider webhook event receipt table remain outside tenant RLS and are constrained by their own query and authorization paths.

## Verification

The PostgreSQL integration test runs under the non-superuser application role and checks that:
- tenant A sees only tenant A member rows
- tenant B sees only tenant B member rows
- no tenant context returns no member rows

Never run RLS tests as PostgreSQL superuser or table owner: those roles can bypass RLS and invalidate the test.
