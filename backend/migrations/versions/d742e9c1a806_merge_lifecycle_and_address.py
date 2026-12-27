"""Merge the order lifecycle and delivery address revisions."""

from typing import Sequence, Union


revision: str = "d742e9c1a806"
down_revision: Union[str, tuple[str, str], None] = (
    "b4a1f2c83d09",
    "c14b7a29d63e",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
