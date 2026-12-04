"""CLI script exporting the FastAPI OpenAPI 3.1 schema to `backend/openapi.yaml`."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from app.main import create_app

DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "openapi.yaml"


def export_schema(output_path: Path = DEFAULT_OUTPUT) -> Path:
    """Build the FastAPI app offline and serialize its OpenAPI schema to YAML."""
    app = create_app()
    spec = app.openapi()
    output_path.write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export OpenAPI schema to YAML.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    written = export_schema(args.output)
    print(f"Exported OpenAPI schema to {written}")


if __name__ == "__main__":
    main()
