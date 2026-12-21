from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.discovery_schemas import DishDetails, RestaurantMenu, RestaurantSummary
from app.db.models import Dish, Restaurant
from app.db.session import get_db
from app.services.discovery import get_restaurant_menu_records, search_restaurant_records


router = APIRouter(prefix="/api", tags=["restaurant discovery"])


@router.get("/restaurants", response_model=list[RestaurantSummary])
def list_restaurants(
    name: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    city: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    cuisine: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    is_open: bool | None = None,
    price_band: Annotated[int | None, Query(ge=1, le=4)] = None,
    min_rating: Annotated[Decimal | None, Query(ge=0, le=5)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session: Session = Depends(get_db),
) -> list[Restaurant]:
    return search_restaurant_records(
        session,
        name=name,
        city=city,
        cuisine=cuisine,
        is_open=is_open,
        price_band=price_band,
        min_rating=min_rating,
        limit=limit,
        offset=offset,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenu)
def get_restaurant_menu(
    restaurant_id: Annotated[str, Path(pattern=r"^R\d{3}$")],
    session: Session = Depends(get_db),
) -> RestaurantMenu:
    restaurant, dishes = get_restaurant_menu_records(session, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
    return RestaurantMenu(
        restaurant=RestaurantSummary.model_validate(restaurant),
        dishes=[DishDetails.model_validate(dish) for dish in dishes],
    )


@router.get("/dishes/{dish_id}", response_model=DishDetails)
def get_dish(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    session: Session = Depends(get_db),
) -> Dish:
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dish not found")
    return dish
