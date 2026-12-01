DO $$
DECLARE secret text := rtrim(pg_read_file('/run/hr-secrets/db_app_password'), E'\r\n');
BEGIN
  IF length(secret) < 20 THEN
    RAISE EXCEPTION 'Application database password must have at least 20 characters';
  END IF;
  EXECUTE format('CREATE ROLE hr_app LOGIN PASSWORD %L', secret);
END $$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO hr_app;
GRANT CONNECT ON DATABASE hr TO hr_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hr_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO hr_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hr_owner IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO hr_app;