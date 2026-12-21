"""Allow anonymous challenge users and constrain challenge data."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261221_0002"
down_revision: Union[str, None] = "20261221_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("users", "name", existing_type=sa.String(length=120), nullable=True)
    op.alter_column("users", "email", existing_type=sa.String(length=320), nullable=True)
    op.alter_column("users", "address", existing_type=sa.String(length=500), nullable=True)

    op.create_check_constraint(
        "ck_dishes_price_nonnegative", "dishes", "price >= 0"
    )
    op.create_check_constraint(
        "ck_dishes_spice_level_range", "dishes", "spice_level BETWEEN 0 AND 5"
    )
    op.alter_column(
        "dishes",
        "spice_level",
        existing_type=sa.Integer(),
        comment="0 means unrated or unspecified; exclude it from confirmed spice-level filtering.",
    )
    op.create_check_constraint(
        "ck_dishes_veg_type", "dishes", "veg_type IN ('veg', 'egg', 'nonveg')"
    )
    op.create_check_constraint(
        "ck_dishes_rating_range", "dishes", "rating BETWEEN 0 AND 5"
    )
    op.create_check_constraint(
        "ck_restaurants_price_band_range", "restaurants", "price_band BETWEEN 1 AND 4"
    )
    op.create_check_constraint(
        "ck_restaurants_rating_range", "restaurants", "rating BETWEEN 0 AND 5"
    )
    op.create_check_constraint(
        "ck_cart_items_quantity_positive", "cart_items", "quantity > 0"
    )
    op.create_check_constraint(
        "ck_order_items_quantity_positive", "order_items", "quantity > 0"
    )


def downgrade() -> None:
    connection = op.get_bind()
    nullable_values = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM users "
            "WHERE name IS NULL OR email IS NULL OR address IS NULL"
        )
    ).scalar_one()
    if nullable_values:
        raise RuntimeError(
            "Cannot restore required user fields while users have NULL name, email, or address values. "
            "Provide values for those users before retrying the downgrade."
        )

    op.drop_constraint("ck_order_items_quantity_positive", "order_items", type_="check")
    op.drop_constraint("ck_cart_items_quantity_positive", "cart_items", type_="check")
    op.drop_constraint("ck_restaurants_rating_range", "restaurants", type_="check")
    op.drop_constraint("ck_restaurants_price_band_range", "restaurants", type_="check")
    op.drop_constraint("ck_dishes_rating_range", "dishes", type_="check")
    op.drop_constraint("ck_dishes_veg_type", "dishes", type_="check")
    op.drop_constraint("ck_dishes_spice_level_range", "dishes", type_="check")
    op.drop_constraint("ck_dishes_price_nonnegative", "dishes", type_="check")

    op.alter_column("users", "address", existing_type=sa.String(length=500), nullable=False)
    op.alter_column("users", "email", existing_type=sa.String(length=320), nullable=False)
    op.alter_column("users", "name", existing_type=sa.String(length=120), nullable=False)
    op.alter_column("dishes", "spice_level", existing_type=sa.Integer(), comment=None)
