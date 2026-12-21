from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cart_schemas import (
    AddCartItemRequest,
    CartItemResponse,
    CartResponse,
    UpdateCartItemRequest,
)
from app.api.dependencies import get_current_user
from app.db.models import Cart, CartItem, Dish, User
from app.db.session import get_db


router = APIRouter(prefix="/api/cart", tags=["shopping cart"])


def _lock_user_row(session: Session, user_id: UUID) -> None:
    """Serialize cart writes for one user, including creation of their first cart."""
    session.scalar(select(User.id).where(User.id == user_id).with_for_update())


def _find_active_cart(session: Session, user_id: UUID) -> Cart | None:
    return session.scalar(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == "ACTIVE")
        .order_by(Cart.created_at.desc(), Cart.id.desc())
        .limit(1)
    )


def _cart_response(session: Session, cart: Cart | None) -> CartResponse:
    if cart is None:
        return CartResponse(
            cart_id=None,
            status=None,
            items=[],
            subtotal=Decimal("0.00"),
            total=Decimal("0.00"),
        )

    rows = session.execute(
        select(CartItem, Dish)
        .join(Dish, Dish.id == CartItem.dish_id)
        .where(CartItem.cart_id == cart.id)
        .order_by(Dish.id)
    )
    items: list[CartItemResponse] = []
    subtotal = Decimal("0.00")
    for cart_item, dish in rows:
        current_price = Decimal(dish.price)
        line_subtotal = current_price * cart_item.quantity
        subtotal += line_subtotal
        items.append(
            CartItemResponse(
                dish_id=dish.id,
                name=dish.name,
                quantity=cart_item.quantity,
                unit_price=current_price,
                subtotal=line_subtotal,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=dish.allergens,
                spice_level=dish.spice_level,
                rating=dish.rating,
            )
        )

    return CartResponse(
        cart_id=cart.id,
        status=cart.status,
        items=items,
        subtotal=subtotal,
        total=subtotal,
    )


@router.get("", response_model=CartResponse)
def get_cart(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return _cart_response(session, _find_active_cart(session, user.id))


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: AddCartItemRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        _lock_user_row(session, user.id)
        dish = session.get(Dish, payload.dish_id)
        if dish is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dish not found")

        cart = _find_active_cart(session, user.id)
        if cart is None:
            cart = Cart(user_id=user.id, status="ACTIVE")
            session.add(cart)
            session.flush()

        cart_item = session.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        )
        if cart_item is None:
            cart_item = CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=payload.quantity,
                unit_price=dish.price,
            )
            session.add(cart_item)
        else:
            cart_item.quantity += payload.quantity
            cart_item.unit_price = dish.price
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _cart_response(session, _find_active_cart(session, user.id))


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        _lock_user_row(session, user.id)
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
        cart_item.quantity = payload.quantity
        cart_item.unit_price = dish.price
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _cart_response(session, _find_active_cart(session, user.id))


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")],
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        _lock_user_row(session, user.id)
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

    return _cart_response(session, _find_active_cart(session, user.id))
