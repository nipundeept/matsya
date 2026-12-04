"""Initial schema migration for Fisherman App.

Creates the ``postgis`` and ``vector`` extensions and defines the tables that
are currently implemented in ``app.users.models`` and ``app.whatsapp.models``.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import func, text

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("phone_number", sa.String(16), nullable=False),
        sa.Column("display_name", sa.String(100), nullable=True),
        sa.Column("fisher_id_code", sa.String(50), nullable=True),
        sa.Column("language", sa.String(2), nullable=False, server_default=text("'kn'")),
        sa.Column("home_site_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("consent_phone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_location_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=text("true")),
        sa.Column("tokens_valid_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        sa.UniqueConstraint("phone_number", name="uq_users_phone_number"),
        sa.CheckConstraint("phone_number ~ '^\\+[1-9][0-9]{7,14}$'", name="phone_e164"),
        sa.CheckConstraint("language IN ('kn', 'en', 'hi')", name="language"),
        sa.Index("uq_users_fisher_id_code", "fisher_id_code", unique=True),
        sa.Index("ix_users_home_site_id", "home_site_id"),
        # ForeignKey to landing_sites omitted until advisory models are merged.
    )

    op.create_table(
        "emergency_contacts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("phone_number", sa.String(16), nullable=False),
        sa.Column(
            "opt_in_status",
            sa.String(10),
            nullable=False,
            server_default=text("'PENDING'"),
        ),
        sa.Column("opt_in_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opted_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        sa.UniqueConstraint("user_id", "phone_number", name="uq_emergency_contacts_user_phone"),
        sa.CheckConstraint("phone_number ~ '^\\+[1-9][0-9]{7,14}$'", name="phone_e164"),
        sa.CheckConstraint(
            "opt_in_status IN ('PENDING', 'ACTIVE', 'DECLINED', 'REVOKED')",
            name="opt_in_status",
        ),
        sa.CheckConstraint(
            "opt_in_status <> 'ACTIVE' OR opted_in_at IS NOT NULL",
            name="active_has_opt_in_time",
        ),
        sa.Index("ix_emergency_contacts_phone_status", "phone_number", "opt_in_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "number_change_requests",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("old_phone", sa.String(16), nullable=False),
        sa.Column("new_phone", sa.String(16), nullable=False),
        sa.Column("old_code_hash", sa.String(128), nullable=False),
        sa.Column("new_code_hash", sa.String(128), nullable=False),
        sa.Column("old_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cooling_off_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default=text("'PENDING'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_attempts", sa.Integer, nullable=False, server_default=text("0")),
        sa.CheckConstraint("old_phone ~ '^\\+[1-9][0-9]{7,14}$'", name="old_phone_e164"),
        sa.CheckConstraint("new_phone ~ '^\\+[1-9][0-9]{7,14}$'", name="new_phone_e164"),
        sa.CheckConstraint("old_phone <> new_phone", name="phones_differ"),
        sa.CheckConstraint(
            "status IN ('PENDING', 'COOLING_OFF', 'COMPLETED', 'CANCELLED', 'EXPIRED')",
            name="status",
        ),
        sa.CheckConstraint(
            "status <> 'COOLING_OFF' OR cooling_off_until IS NOT NULL",
            name="cooling_off_has_end",
        ),
        sa.Index(
            "uq_number_change_one_open_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'COOLING_OFF')"),
        ),
        sa.Index("ix_number_change_new_phone", "new_phone"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "website_login_codes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("phone_number", sa.String(16), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default=text("'PENDING'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("code_hash", name="uq_website_login_codes_code_hash"),
        sa.CheckConstraint(
            "phone_number IS NULL OR phone_number ~ '^\\+[1-9][0-9]{7,14}$'",
            name="phone_e164",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'VERIFIED', 'EXPIRED', 'CONSUMED')",
            name="status",
        ),
        sa.CheckConstraint(
            "status NOT IN ('VERIFIED', 'CONSUMED') OR verified_at IS NOT NULL",
            name="verified_has_time",
        ),
        sa.Index("ix_website_login_codes_status_expires", "status", "expires_at"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "whatsapp_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("phone_number", sa.String(16), nullable=True),
        sa.Column("wa_user_id", sa.String(150), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("state", sa.String(32), nullable=False, server_default=text("'NEW_USER'")),
        sa.Column(
            "context_jsonb",
            postgresql.JSONB,
            nullable=False,
            server_default=text("'{}'::jsonb"),
        ),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        sa.UniqueConstraint("phone_number", name="uq_whatsapp_sessions_phone_number"),
        sa.UniqueConstraint("wa_user_id", name="uq_whatsapp_sessions_wa_user_id"),
        sa.CheckConstraint(
            "phone_number IS NOT NULL OR wa_user_id IS NOT NULL",
            name="identifier",
        ),
        sa.CheckConstraint(
            "state IN ('NEW_USER','IDLE_MENU','SAFETY_QA','SOS_MENU',"
            "'AWAITING_SAFE_ROUTE_PIN','ACCOUNT_MENU','NUMBER_CHANGE_2FA','WEB_LOGIN_CODE')",
            name="state",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.Index("ix_whatsapp_sessions_user", "user_id"),
    )

    op.create_table(
        "whatsapp_message_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("wa_message_id", sa.String(255), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("phone_number", sa.String(16), nullable=True),
        sa.Column("wa_user_id", sa.String(150), nullable=True),
        sa.Column("message_type", sa.String(32), nullable=False),
        sa.Column("payload_jsonb", postgresql.JSONB, nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        sa.UniqueConstraint("wa_message_id", name="uq_whatsapp_message_log_wa_message_id"),
        sa.CheckConstraint("direction IN ('INBOUND','OUTBOUND')", name="direction"),
        sa.CheckConstraint(
            "phone_number IS NOT NULL OR wa_user_id IS NOT NULL",
            name="identifier",
        ),
        sa.Index("ix_whatsapp_message_log_phone", "phone_number"),
        sa.Index("ix_whatsapp_message_log_user", "wa_user_id"),
    )


def downgrade() -> None:
    op.drop_table("whatsapp_message_log")
    op.drop_table("whatsapp_sessions")
    op.drop_table("website_login_codes")
    op.drop_table("number_change_requests")
    op.drop_table("emergency_contacts")
    op.drop_table("users")
