"""Track the separate approval required for orders over ₹2,000."""

from alembic import op
import sqlalchemy as sa


revision = "20261223_0007"
down_revision = "20261223_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "order_confirmations",
        sa.Column("high_value_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("order_confirmations", "high_value_confirmed_at")
