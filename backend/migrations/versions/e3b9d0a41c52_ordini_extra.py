"""ordini extra dopo il primo pagamento (intent 0009, ADR 0005)

`order_item.extra`: la voce è stata inserita quando la sessione aveva già un pagamento.
`payment.people` può valere 0: un pagamento di soli extra non conta come persona.
Compatibile con il codice precedente (ADR 0002): la colonna ha un default e il codice vecchio
scrive sempre `people` ≥ 1.

Revision ID: e3b9d0a41c52
Revises: b81f4e6a2c37
Create Date: 2026-12-20 10:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "e3b9d0a41c52"
down_revision = "b81f4e6a2c37"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "order_item",
        sa.Column("extra", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.drop_constraint("payment_people_positive", "payment", type_="check")
    op.create_check_constraint("payment_people_not_negative", "payment", "people >= 0")


def downgrade() -> None:
    # Un pagamento di soli extra (people = 0) torna a valere una persona: il CHECK vecchio
    # non ammette 0.
    op.execute("UPDATE payment SET people = 1 WHERE people = 0")
    op.drop_constraint("payment_people_not_negative", "payment", type_="check")
    op.create_check_constraint("payment_people_positive", "payment", "people > 0")
    op.drop_column("order_item", "extra")
