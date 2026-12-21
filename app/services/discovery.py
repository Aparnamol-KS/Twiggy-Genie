"""Shared restaurant discovery queries for REST and MCP interfaces."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Dish, Restaurant


def search_restaurant_records(
    session: Session,
    *,
    name: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    is_open: bool | None = None,
    price_band: int | None = None,
    min_rating: Decimal | float | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Restaurant]:
    """Apply the shared discovery filters and stable ID ordering."""
    query = select(Restaurant)
    if name is not None:
        query = query.where(Restaurant.name.ilike(f"%{name}%"))
    if city is not None:
        query = query.where(Restaurant.city.ilike(city))
    if cuisine is not None:
        query = query.where(Restaurant.cuisine.ilike(cuisine))
    if is_open is not None:
        query = query.where(Restaurant.is_open.is_(is_open))
    if price_band is not None:
        query = query.where(Restaurant.price_band == price_band)
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)

    return list(session.scalars(query.order_by(Restaurant.id).offset(offset).limit(limit)))


def get_restaurant_menu_records(
    session: Session,
    restaurant_id: str,
) -> tuple[Restaurant | None, list[Dish]]:
    """Load one restaurant and its dishes, or return no restaurant and no dishes."""
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        return None, []
    dishes = list(
        session.scalars(
            select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
        )
    )
    return restaurant, dishes
