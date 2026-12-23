from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cart_schemas import (
    AddCartItemRequest,
    CartResponse,
    UpdateCartItemRequest,
)
from app.api.dependencies import get_current_user
from app.db.models import Cart, CartItem, Dish, User
from app.db.session import get_db
from app.services.cart import add_dish_to_cart, cart_response, find_active_cart, lock_user_row, validate_dish_for_user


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
    try:
        lock_user_row(session, user.id)
        row = session.execute(
            select(CartItem, Dish)
            .join(Cart, Cart.id == CartItem.cart_id)
            .join(Dish, Dish.id == CartItem.dish_id)
            .where(
                Cart.user_id == user.id,
                Cart.status == "ACTIVE",
                CartItem.dish_id == dish_id,
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")

        cart_item, dish = row
        validate_dish_for_user(user, dish)
        cart_item.quantity = payload.quantity
        cart_item.unit_price = dish.price
        session.commit()
    except Exception:
        session.rollback()
        raise

    return cart_response(session, find_active_cart(session, user.id))


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        lock_user_row(session, user.id)
        row = session.execute(
            select(CartItem)
            .join(Cart, Cart.id == CartItem.cart_id)
            .where(
                Cart.user_id == user.id,
                Cart.status == "ACTIVE",
                CartItem.dish_id == dish_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")

        session.delete(row)
        session.commit()
    except Exception:
        session.rollback()
        raise

    return cart_response(session, find_active_cart(session, user.id))
