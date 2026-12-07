-- Read-only assessment; execute only with an authorized account.
BEGIN READ ONLY;
SELECT current_user AS runtime_role,
       rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication
FROM pg_roles WHERE rolname = current_user;
SELECT count(*) AS owned_application_tables
FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user;
SELECT count(*) AS privileged_role_memberships FROM pg_roles
WHERE rolname IN ('pg_read_server_files','pg_write_server_files','pg_execute_server_program')
AND pg_has_role(current_user, oid, 'MEMBER');
SELECT count(*) AS tables_with_rls
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind='r' AND c.relrowsecurity;
ROLLBACK;
