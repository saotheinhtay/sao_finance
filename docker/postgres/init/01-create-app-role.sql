-- Create the least-privileged API runtime role.
-- The Compose service injects SAO_APP_PASSWORD from the environment.
\getenv app_password SAO_APP_PASSWORD
\if :{?app_password}
\else
  \echo 'SAO_APP_PASSWORD must be set for PostgreSQL initialization'
  \quit 3
\endif

CREATE ROLE sao_app
  LOGIN
  PASSWORD :'app_password'
  NOSUPERUSER
  NOCREATEDB
  NOCREATEROLE
  NOINHERIT
  NOREPLICATION
  NOBYPASSRLS;

SELECT format('GRANT CONNECT ON DATABASE %I TO sao_app', current_database()) \\gexec
GRANT USAGE ON SCHEMA public TO sao_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sao_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO sao_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO sao_app;

ALTER DEFAULT PRIVILEGES FOR ROLE sao IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sao_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sao IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO sao_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sao IN SCHEMA public
  GRANT EXECUTE ON FUNCTIONS TO sao_app;
