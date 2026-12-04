# FILE:                  backend/app/__init__.py
# PURPOSE:               Root Python package marker for the Fisher Safety App backend application.
# FEATURES:              Dual-channel backend (Web REST API + WhatsApp Cloud API) across F1-F26
# TECH:                  Python 3.12 package structure.
# CONTENTS TO IMPLEMENT:
#   - Package docstring or `__version__` string if needed; keep side-effect free so Alembic and scripts import cleanly.
# INPUTS:                Imported by Uvicorn (`app.main:app`), Alembic (`alembic/env.py`), and `scripts/*`.
# OUTPUTS:               None.
# CONNECTS TO:           backend/app/main.py, backend/app/core/*.
# DATA NOTES:            None.
# GOTCHAS:               Avoid importing heavy ML/geospatial modules at package root so CLI scripts stay fast.
# TODO:                  1) Keep package marker lightweight with optional `__version__` export.

__version__ = "0.1.0"
__all__ = ["__version__"]

