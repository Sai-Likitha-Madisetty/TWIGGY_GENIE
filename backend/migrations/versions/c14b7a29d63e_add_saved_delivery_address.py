"""Add a saved delivery address to user profiles.

Revision ID: c14b7a29d63e
Revises: 9f3c1a8b7d21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c14b7a29d63e"
down_revision: Union[str, None] = "9f3c1a8b7d21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("delivery_address", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "delivery_address")
