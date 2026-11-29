-- Runs once when the Postgres volume is created.
CREATE ROLE resolvedesk_app LOGIN PASSWORD 'resolvedesk_app'
  NOSUPERUSER NOBYPASSRLS NOCREATEDB;
GRANT CONNECT ON DATABASE resolvedesk TO resolvedesk_app;
GRANT USAGE, CREATE ON SCHEMA public TO resolvedesk_app;
