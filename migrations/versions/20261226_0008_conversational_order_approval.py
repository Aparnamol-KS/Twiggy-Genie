"""Record explicit conversational approval for an order preview."""

from alembic import op
import sqlalchemy as sa


revision = "20261226_0008"
down_revision = "20261223_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "order_confirmations",
        sa.Column("conversational_approved_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("order_confirmations", "conversational_approved_at")
