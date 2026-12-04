-- FILE:                  backend/db/init_extensions.sql
-- PURPOSE:               PostgreSQL initialization SQL ensuring PostGIS and pgvector extensions exist on first container boot.
-- FEATURES:              Spatial GIS queries (F8-F13, F19, F21) and vector similarity search (F6)
-- TECH:                  PostgreSQL DDL (`CREATE EXTENSION`).
-- CONTENTS TO IMPLEMENT:
--   - `CREATE EXTENSION IF NOT EXISTS postgis;`
--   - `CREATE EXTENSION IF NOT EXISTS vector;`
--   - `CREATE EXTENSION IF NOT EXISTS "uuid-ossp";` (optional if using `gen_random_uuid()` built-in)
-- INPUTS:                Executed automatically by PostgreSQL entrypoint on fresh volume initialization.
-- OUTPUTS:               Enables `geometry(..., 4326)` types, GIST spatial indexes, `vector` column type, and HNSW/IVFFlat operators.
-- CONNECTS TO:           backend/db/Dockerfile, backend/alembic/versions/0001_initial_schema.py.
-- DATA NOTES:            `alembic` migration `0001_initial_schema.py` must also execute `CREATE EXTENSION IF NOT EXISTS` idempotently for non-Docker DBs.
-- GOTCHAS:               Docker entrypoint scripts only run when `pg_data` volume is empty.
-- TODO:                  1) Add idempotent `CREATE EXTENSION IF NOT EXISTS postgis;` and `CREATE EXTENSION IF NOT EXISTS vector;` statements.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;

