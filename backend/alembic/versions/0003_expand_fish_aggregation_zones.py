"""expand_fish_aggregation_zones

Revision ID: 0003_expand_fish_zones
Revises: 0002_person_a_and_c_models
Create Date: 2026-12-04 14:49:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_expand_fish_zones"
down_revision: str | Sequence[str] | None = "0002_person_a_and_c_models"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add rich PFZ/FAD species, oceanography, radius, and active metadata columns."""
    op.add_column(
        "fish_aggregation_zones",
        sa.Column(
            "name",
            sa.String(length=150),
            server_default=sa.text("'Offshore PFZ Sector'"),
            nullable=False,
        ),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column(
            "zone_type",
            sa.String(length=16),
            server_default=sa.text("'PFZ'"),
            nullable=False,
        ),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("latitude", sa.Float(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("longitude", sa.Float(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column(
            "radius_km",
            sa.Float(),
            server_default=sa.text("5.0"),
            nullable=False,
        ),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column(
            "target_species",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("sea_surface_temp_c", sa.Float(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("chlorophyll_mg_m3", sa.Float(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("depth_meters", sa.Float(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("advisory_note", sa.Text(), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "fish_aggregation_zones",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_fish_aggregation_zones_is_active"),
        "fish_aggregation_zones",
        ["is_active"],
        unique=False,
    )
    op.create_check_constraint(
        "zone_type",
        "fish_aggregation_zones",
        "zone_type IN ('PFZ', 'FAD', 'REEF')",
    )


def downgrade() -> None:
    """Revert fish_aggregation_zones expansion columns."""
    op.drop_constraint("zone_type", "fish_aggregation_zones", type_="check")
    op.drop_index(op.f("ix_fish_aggregation_zones_is_active"), table_name="fish_aggregation_zones")
    op.drop_column("fish_aggregation_zones", "is_active")
    op.drop_column("fish_aggregation_zones", "valid_until")
    op.drop_column("fish_aggregation_zones", "advisory_note")
    op.drop_column("fish_aggregation_zones", "depth_meters")
    op.drop_column("fish_aggregation_zones", "chlorophyll_mg_m3")
    op.drop_column("fish_aggregation_zones", "sea_surface_temp_c")
    op.drop_column("fish_aggregation_zones", "target_species")
    op.drop_column("fish_aggregation_zones", "radius_km")
    op.drop_column("fish_aggregation_zones", "longitude")
    op.drop_column("fish_aggregation_zones", "latitude")
    op.drop_column("fish_aggregation_zones", "zone_type")
    op.drop_column("fish_aggregation_zones", "name")
