"""Add evaluation budgets and high-value order reconfirmation state.

Revision ID: 9f3c1a8b7d21
Revises: e30e75fbd800
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f3c1a8b7d21"
down_revision: Union[str, None] = "e30e75fbd800"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("budget", sa.Float(), nullable=True))
    op.add_column(
        "order_confirmations",
        sa.Column("requires_reconfirmation", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("reconfirmation_token_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("reconfirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("reconfirmation_consumed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("order_confirmations", "reconfirmation_consumed_at")
    op.drop_column("order_confirmations", "reconfirmed_at")
    op.drop_column("order_confirmations", "reconfirmation_token_hash")
    op.drop_column("order_confirmations", "requires_reconfirmation")
    op.drop_column("users", "budget")
