"""menu: categorie gestite dal ristoratore (intent 0006)

Tabella nuova `menu_category`; `menu_item.category` resta testo (compatibile con il codice
precedente, ADR 0002). Ogni ristorante riceve come categorie i nomi già usati dai suoi piatti,
nell'ordine mostrato finora: le sei del prototipo prima, poi in ordine alfabetico.

Revision ID: b81f4e6a2c37
Revises: a7d3f5c20b91
Create Date: 2026-12-19 21:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "b81f4e6a2c37"
down_revision = "a7d3f5c20b91"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "menu_category",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_menu_category_restaurant_id"), "menu_category", ["restaurant_id"], unique=False
    )
    op.create_index(
        "uq_menu_category_name",
        "menu_category",
        ["restaurant_id", sa.text("lower(name)")],
        unique=True,
    )
    # Un nome per ogni variante di maiuscole (si tiene la prima in ordine alfabetico).
    op.execute(
        """
        INSERT INTO menu_category (restaurant_id, name, position)
        SELECT restaurant_id, name,
               (ROW_NUMBER() OVER (
                   PARTITION BY restaurant_id
                   ORDER BY COALESCE(array_position(
                       ARRAY['antipasti','primi','secondi','contorni','dolci','bevande'],
                       lower(name)), 7), name
               ) - 1)::int
        FROM (
            SELECT DISTINCT ON (restaurant_id, lower(btrim(category)))
                   restaurant_id, btrim(category) AS name
            FROM menu_item
            WHERE btrim(category) <> ''
            ORDER BY restaurant_id, lower(btrim(category)), btrim(category)
        ) AS nomi
        """
    )


def downgrade() -> None:
    op.drop_index("uq_menu_category_name", table_name="menu_category")
    op.drop_index(op.f("ix_menu_category_restaurant_id"), table_name="menu_category")
    op.drop_table("menu_category")
