-- ===========================================
-- TEKUP Admission System - PostgreSQL Init
-- ===========================================
-- This script runs on first container startup

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Create schemas
CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS keycloak;

-- Set default search path
ALTER DATABASE tekup_admission SET search_path TO app, public;

-- Grant permissions (for the tekup user)
GRANT ALL ON SCHEMA app TO tekup;
GRANT ALL ON SCHEMA keycloak TO tekup;
GRANT ALL ON SCHEMA public TO tekup;

-- Create app user role for better security (optional)
-- DO $$
-- BEGIN
--     IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
--         CREATE ROLE app_user;
--     END IF;
-- END
-- $$;

-- Log successful initialization
DO $$
BEGIN
    RAISE NOTICE 'PostgreSQL initialized successfully with pgvector extension';
END
$$;
