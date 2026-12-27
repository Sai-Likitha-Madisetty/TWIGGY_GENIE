"""Use the challenge lifecycle states for persisted orders."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4a1f2c83d09"
down_revision: Union[str, None] = "9f3c1a8b7d21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUS_MAP = {
    "received": "PLACED",
    "confirmed": "ACCEPTED",
    "preparing": "PREPARING",
    "out_for_delivery": "OUT_FOR_DELIVERY",
    "delivered": "DELIVERED",
    "cancelled": "CANCELLED",
}


def _update_statuses(mapping: dict[str, str]) -> None:
    connection = op.get_bind()
    for table in ("orders", "order_status_history"):
        for old_status, new_status in mapping.items():
            connection.execute(
                sa.text(f"UPDATE {table} SET status = :new WHERE status = :old"),
                {"new": new_status, "old": old_status},
            )


def upgrade() -> None:
    _update_statuses(STATUS_MAP)


def downgrade() -> None:
    _update_statuses({value: key for key, value in STATUS_MAP.items()})
