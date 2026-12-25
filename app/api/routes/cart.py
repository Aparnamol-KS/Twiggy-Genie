from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.api.cart_schemas import (
    AddCartItemRequest,
    CartResponse,
    UpdateCartItemRequest,
)
from app.api.dependencies import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services.cart import (
    add_dish_to_cart,
    cart_response,
    find_active_cart,
    remove_dish_from_cart,
    update_cart_dish_quantity,
)


router = APIRouter(prefix="/api/cart", tags=["shopping cart"])


@router.get("", response_model=CartResponse)
def get_cart(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return cart_response(session, find_active_cart(session, user.id))


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: AddCartItemRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return add_dish_to_cart(session, user.id, payload.dish_id, payload.quantity)


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return update_cart_dish_quantity(session, user.id, dish_id, payload.quantity)


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return remove_dish_from_cart(session, user.id, dish_id)
