"""Add optional customer delivery coordinates for ETA estimates."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_0005"
down_revision: Union[str, None] = "20261221_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("delivery_latitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("users", sa.Column("delivery_longitude", sa.Numeric(9, 6), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "delivery_longitude")
    op.drop_column("users", "delivery_latitude")
