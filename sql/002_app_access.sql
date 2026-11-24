-- The chat app's managed identity: read-only on the early-warning schema, nothing else.
-- Run with tools/run_sql.py (substitutes ${EWS_APP_NAME} from .env).
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '${EWS_APP_NAME}')
    CREATE USER [${EWS_APP_NAME}] FROM EXTERNAL PROVIDER;
GRANT SELECT ON SCHEMA::ews TO [${EWS_APP_NAME}];
