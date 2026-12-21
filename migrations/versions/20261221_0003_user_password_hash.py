"""Add optional password hashes to users."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_0003"
down_revision: Union[str, None] = "20261221_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    password_hashes = connection.execute(
        sa.text("SELECT COUNT(*) FROM users WHERE password_hash IS NOT NULL")
    ).scalar_one()
    if password_hashes:
        raise RuntimeError(
            "Cannot remove password_hash while registered users have password hashes. "
            "This downgrade would discard authentication data."
        )
    op.drop_column("users", "password_hash")
