# FILE:                  backend/db/Dockerfile
# PURPOSE:               PostgreSQL database container image combining PostGIS spatial extensions and pgvector similarity search.
# FEATURES:              Spatial geofencing & routing, Vector embeddings for grounded RAG
# TECH:                  PostgreSQL 16 + PostGIS 3.4 + pgvector, `docker-entrypoint-initdb.d` SQL bootstrap.
# CONTENTS TO IMPLEMENT:
#   - Base image supporting both PostGIS and pgvector (e.g., `pgvector/pgvector:pg16` with `postgresql-16-postgis-3` installed, or `postgis/postgis:16-3.4` with `postgresql-16-pgvector`)
#   - Copy `init_extensions.sql` into `/docker-entrypoint-initdb.d/01_init_extensions.sql`
# INPUTS:                `backend/db/init_extensions.sql`.
# OUTPUTS:               Database image ready for `SRID 4326` geometry columns and `VECTOR(EMBEDDING_DIM)` embeddings.
# CONNECTS TO:           docker-compose.yml, backend/db/init_extensions.sql, backend/alembic/versions/0001_initial_schema.py.
# DATA NOTES:            Postgres major version in the base image must match the installed PostGIS and pgvector apt package versions.
# GOTCHAS:               Ensure both extensions are available in `template1` or enabled in the target database before Alembic runs.
# TODO:                  1) Select Postgres 16 base image and install matching PostGIS + pgvector packages 2) Copy `init_extensions.sql` into `/docker-entrypoint-initdb.d/`.

#rm -rf /var/lib/apt/lists/*: Deletes the downloaded package catalog in the same RUN layer so it doesn't bloat the final Docker image.


# NOTE: Using pgvector/pgvector:pg16 instead of postgis/postgis:16-* because the postgis image
#       is based on Debian Bullseye, where apt.postgresql.org bullseye-pgdg returns 404.
FROM pgvector/pgvector:pg16

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-postgis-3 \
    && rm -rf /var/lib/apt/lists/*

COPY init_extensions.sql /docker-entrypoint-initdb.d/01_init_extensions.sql
