"""sale del ristorante (intent 0013)

Tabella nuova `room` e `restaurant_table.room_id` facoltativo (nullo = «Senza sala»): solo
aggiunte, quindi il codice precedente continua a leggere e creare tavoli (ADR 0002). Eliminare
una sala lascia i suoi tavoli senza sala (ON DELETE SET NULL).

Revision ID: a9c4e7b2d615
Revises: f2c6a8d1e739
Create Date: 2026-12-29 10:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "a9c4e7b2d615"
down_revision = "f2c6a8d1e739"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "room",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_room_restaurant_id"), "room", ["restaurant_id"], unique=False)
    op.create_index("uq_room_name", "room", ["restaurant_id", sa.text("lower(name)")], unique=True)
    op.add_column("restaurant_table", sa.Column("room_id", sa.Integer(), nullable=True))
    op.create_index(
        op.f("ix_restaurant_table_room_id"), "restaurant_table", ["room_id"], unique=False
    )
    op.create_foreign_key(
        "restaurant_table_room_id_fkey",
        "restaurant_table",
        "room",
        ["room_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("restaurant_table_room_id_fkey", "restaurant_table", type_="foreignkey")
    op.drop_index(op.f("ix_restaurant_table_room_id"), table_name="restaurant_table")
    op.drop_column("restaurant_table", "room_id")
    op.drop_index("uq_room_name", table_name="room")
    op.drop_index(op.f("ix_room_restaurant_id"), table_name="room")
    op.drop_table("room")
