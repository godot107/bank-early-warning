-- The rebuild job's managed identity (Data Factory -> Container Apps job): may rebuild the ews schema only.
-- Run with tools/run_sql.py (substitutes ${EWS_PIPELINE_IDENTITY} from .env).
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '${EWS_PIPELINE_IDENTITY}')
    CREATE USER [${EWS_PIPELINE_IDENTITY}] FROM EXTERNAL PROVIDER;
GRANT SELECT, INSERT, UPDATE, DELETE, ALTER ON SCHEMA::ews TO [${EWS_PIPELINE_IDENTITY}];
GRANT CREATE TABLE, CREATE VIEW TO [${EWS_PIPELINE_IDENTITY}];
