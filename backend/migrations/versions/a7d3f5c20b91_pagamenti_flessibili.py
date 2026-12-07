"""pagamenti flessibili (intent 0005): modo per pagamento, parti, persone, registrato da

Solo aggiunte (ADR 0002): colonne nullable o con default e un CHECK più largo su
`payment.mode` (nuovi valori SPLIT e AMOUNT).

Revision ID: a7d3f5c20b91
Revises: c4a7e2d19f08
Create Date: 2026-12-07 12:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "a7d3f5c20b91"
down_revision = "c4a7e2d19f08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("table_session", sa.Column("parts", sa.Integer(), nullable=True))
    op.create_check_constraint("table_session_parts_positive", "table_session", "parts > 0")
    op.add_column("payment", sa.Column("people", sa.Integer(), server_default="1", nullable=False))
    op.create_check_constraint("payment_people_positive", "payment", "people > 0")
    op.add_column("payment", sa.Column("recorded_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "payment_recorded_by_fkey",
        "payment",
        "app_user",
        ["recorded_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint("payment_mode", "payment", type_="check")
    op.create_check_constraint(
        "payment_mode", "payment", "mode IN ('ROMANA', 'OWN', 'SPLIT', 'AMOUNT')"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM payment_item WHERE payment_id IN "
        "(SELECT id FROM payment WHERE mode IN ('SPLIT', 'AMOUNT'))"
    )
    op.execute("DELETE FROM payment WHERE mode IN ('SPLIT', 'AMOUNT')")
    op.drop_constraint("payment_mode", "payment", type_="check")
    op.create_check_constraint("payment_mode", "payment", "mode IN ('ROMANA', 'OWN')")
    op.drop_constraint("payment_recorded_by_fkey", "payment", type_="foreignkey")
    op.drop_column("payment", "recorded_by")
    op.drop_constraint("payment_people_positive", "payment", type_="check")
    op.drop_column("payment", "people")
    op.drop_constraint("table_session_parts_positive", "table_session", type_="check")
    op.drop_column("table_session", "parts")
