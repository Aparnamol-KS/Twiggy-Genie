"""Store the exact details shown during order preview."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_0004"
down_revision: Union[str, None] = "20261221_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "order_confirmations",
        sa.Column("preview_snapshot", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    populated_snapshots = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM order_confirmations WHERE preview_snapshot IS NOT NULL")
    ).scalar_one()
    if populated_snapshots:
        raise RuntimeError(
            "Cannot remove preview_snapshot while order confirmations contain preview data. "
            "This downgrade would discard confirmation records."
        )
    op.drop_column("order_confirmations", "preview_snapshot")
