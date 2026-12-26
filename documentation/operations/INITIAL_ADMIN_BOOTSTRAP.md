# Initial Holding Administrator Bootstrap

The first holding tenant and super-administrator are created out of band. Public registration cannot create organizations or privileged memberships.

## Preconditions

1. Deploy reviewed database migrations to the intended database.
2. Take a database backup and restrict access to the deployment environment.
3. Set the database connection and a strong SECRET_KEY in the backend environment.
4. Run from the backend/ directory using the API Python environment.

## One-time command

```bash
SAO_ALLOW_INITIAL_BOOTSTRAP=true python -m scripts.bootstrap_holding
```

The command prompts for the holding organization name/code and initial administrator details. Password input is hidden; passwords must be at least 12 characters and are hashed with the configured Argon2 password hasher.

## Fail-closed behavior

- Environment opt-in must be exactly true (case-insensitive).
- Refuses to run if any holding organization already exists.
- Refuses to reuse an existing email or organization code.
- Creates the holding organization, platform-user flag, super-admin membership, and audit event in one transaction.
- Exposes no HTTP endpoint and never accepts a password as a command-line argument.

After successful bootstrap, remove SAO_ALLOW_INITIAL_BOOTSTRAP from the environment. If bootstrap fails, investigate database state before retrying; do not assign privileged roles through public APIs.

## Verification

Sign in through POST /api/v1/auth/login and verify GET /api/v1/organizations/mine returns the holding organization with role super_admin. This procedure has not been executed against a live database as part of this repository change.
