"""sos_location_optional

Revision ID: 0004_sos_location_optional
Revises: 0003_expand_fish_zones
Create Date: 2026-12-04

"""
from collections.abc import Sequence

from geoalchemy2 import Geometry

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_sos_location_optional"
down_revision: str | Sequence[str] | None = "0003_expand_fish_zones"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow an SOS with no GPS fix instead of storing a made-up position."""
    op.alter_column(
        "sos_events", "location", existing_type=Geometry("POINT", srid=4326), nullable=True
    )


def downgrade() -> None:
    """Restore NOT NULL. Fails if SOS events without a location exist; they are not deleted."""
    op.alter_column(
        "sos_events", "location", existing_type=Geometry("POINT", srid=4326), nullable=False
    )
