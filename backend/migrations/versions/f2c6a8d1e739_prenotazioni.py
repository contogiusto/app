"""prenotazioni (intent 0011, ADR 0007)

Solo aggiunte: `restaurant.reservations_enabled` (spento per tutti) e tre tabelle nuove.
Compatibile con il codice precedente (ADR 0002): la colonna ha un default nel DB.

Revision ID: f2c6a8d1e739
Revises: e3b9d0a41c52
Create Date: 2026-12-28 10:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "f2c6a8d1e739"
down_revision = "e3b9d0a41c52"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "restaurant",
        sa.Column("reservations_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "reservation_settings",
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("max_people", sa.Integer(), server_default="20", nullable=False),
        sa.Column("min_notice_hours", sa.Integer(), server_default="2", nullable=False),
        sa.Column("max_advance_days", sa.Integer(), server_default="60", nullable=False),
        sa.CheckConstraint("max_people BETWEEN 1 AND 100", name="reservation_settings_max_people"),
        sa.CheckConstraint(
            "min_notice_hours BETWEEN 0 AND 168", name="reservation_settings_notice"
        ),
        sa.CheckConstraint(
            "max_advance_days BETWEEN 1 AND 180", name="reservation_settings_advance"
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurant.id"]),
        sa.PrimaryKeyConstraint("restaurant_id"),
    )
    op.create_table(
        "reservation_window",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("first_time", sa.Time(), nullable=False),
        sa.Column("last_time", sa.Time(), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="reservation_window_weekday"),
        sa.CheckConstraint("first_time <= last_time", name="reservation_window_order"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_reservation_window_restaurant_id"), "reservation_window", ["restaurant_id"]
    )
    op.create_table(
        "reservation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("people", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("note_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "CONFIRMED",
                "REJECTED",
                "CANCELLED",
                "REVOKED",
                name="reservation_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("token", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("people > 0", name="reservation_people_positive"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurant.id"]),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["decided_by"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token"),
    )
    op.create_index(op.f("ix_reservation_customer_id"), "reservation", ["customer_id"])
    op.create_index(
        "ix_reservation_restaurant_starts", "reservation", ["restaurant_id", "starts_at"]
    )
    op.create_index(
        "ix_reservation_da_anonimizzare",
        "reservation",
        ["starts_at"],
        postgresql_where=sa.text("anonymized_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("reservation")
    op.drop_table("reservation_window")
    op.drop_table("reservation_settings")
    op.drop_column("restaurant", "reservations_enabled")
