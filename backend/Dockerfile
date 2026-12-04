# FILE:                  backend/Dockerfile
# PURPOSE:               Container image definition for the FastAPI backend with GDAL, GEOS, and PROJ system libraries required by geospatial Python packages.
# FEATURES:              Platform runtime, Space/EO raster/vector processing, Voice audio processing
# TECH:                  Python 3.12 slim base image, apt system packages (`gdal-bin`, `libgdal-dev`, `libgeos-dev`, `libproj-dev`, `ffmpeg`), pip/uv install from `pyproject.toml`.
# CONTENTS TO IMPLEMENT:
#   - Base image `python:3.12-slim`
#   - `ENV PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `TZ=Asia/Kolkata`
#   - System apt-get install for build-essential, GDAL/GEOS/PROJ headers, libpq-dev, ffmpeg (for WhatsApp ogg/opus voice notes)
#   - `WORKDIR /app`, copy `pyproject.toml`, install dependencies, copy `app/`, `alembic/`, `config/`, `seeds/`, `scripts/`
#   - Expose HTTP port and default CMD launching single-worker Uvicorn
# INPUTS:                `backend/pyproject.toml`, backend source directories.
# OUTPUTS:               Runnable Docker image capable of NetCDF/GeoTIFF/Shapely/PostGIS/audio operations.
# CONNECTS TO:           docker-compose.yml, backend/pyproject.toml, backend/app/main.py.
# DATA NOTES:            `rasterio` and `shapely` wheels or source builds require matching GDAL/GEOS/PROJ C libraries; `ffmpeg` converts WhatsApp `.ogg` voice notes to `.wav` for STT.
# GOTCHAS:               Keep image layer caching optimal by copying `pyproject.toml` before application code; never run `--workers > 1` with in-process APScheduler.
# TODO:                  1) Install GDAL/GEOS/PROJ/ffmpeg system dependencies 2) Install Python dependencies from `pyproject.toml`
#                        3) Configure non-root user and healthcheck-friendly entrypoint.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Kolkata \
    PYTHONPATH=/app

# System libraries for GDAL/GEOS/PROJ (geospatial), libpq (Postgres), and ffmpeg (WhatsApp ogg/opus audio)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    build-essential \
    gdal-bin \
    libgdal-dev \
    libgeos-dev \
    libproj-dev \
    libpq-dev \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency manifest first for optimal Docker layer caching
COPY pyproject.toml ./
RUN pip install --no-cache-dir uv \
    && uv pip install --system --no-cache -r pyproject.toml --extra dev

# Copy application code, migrations, config, seeds, scripts, and tests
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY app/ ./app/
COPY config/ ./config/
COPY seeds/ ./seeds/
COPY scripts/ ./scripts/
COPY tests/ ./tests/

# Create non-root user and writable audio cache directory
RUN groupadd --system appuser \
    && useradd --system --gid appuser --create-home appuser \
    && mkdir -p /app/audio_cache \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

# Single Uvicorn worker is required because APScheduler runs in-process
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

