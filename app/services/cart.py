"""Shared active-cart queries and operations for REST and MCP."""

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cart_schemas import CartItemResponse, CartResponse
from app.db.models import Cart, CartItem, Dish, OrderConfirmation, User


def validate_dish_for_user(user: User, dish: Dish) -> None:
    """Enforce profile restrictions using only the dataset's structured fields."""
    diet = getattr(user.diet, "value", user.diet)
    allowed = {
        "veg": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
        "jain": {"veg"},
    }
    if diet not in allowed or dish.veg_type not in allowed[diet]:
        raise HTTPException(status_code=400, detail="Dish does not meet your dietary profile")
    if diet == "jain" and dish.jain_friendly is not True:
        raise HTTPException(status_code=400, detail="Dish is not marked Jain friendly")

    declared = {str(item).strip().casefold() for item in (user.allergens or []) if str(item).strip()}
    known_allergens = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
    if not declared.issubset(known_allergens):
        raise HTTPException(status_code=400, detail="Your allergen profile contains an unsupported value; update it before ordering")
    values = dish.allergens
    if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
        raise HTTPException(status_code=400, detail="Dish allergen information is unavailable; it cannot be added safely")
    normalized = {item.strip().casefold() for item in values}
    if not normalized.issubset(known_allergens):
        raise HTTPException(status_code=400, detail="Dish allergen information is unknown; it cannot be added safely")
    if declared.intersection(normalized):
        raise HTTPException(status_code=400, detail="Dish contains an allergen in your profile")


def lock_user_row(session: Session, user_id: UUID) -> None:
    """Serialize cart writes per user, including creation of the first cart."""
    session.scalar(select(User.id).where(User.id == user_id).with_for_update())


def invalidate_order_approvals(session: Session, user_id: UUID) -> None:
    """Clear conversational approval whenever the authenticated user's cart changes."""
    confirmations = session.scalars(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.consumed_at.is_(None),
        )
        .with_for_update()
    ).all()
    for confirmation in confirmations:
        confirmation.conversational_approved_at = None


def find_active_cart(session: Session, user_id: UUID) -> Cart | None:
    return session.scalar(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == "ACTIVE")
        .order_by(Cart.created_at.desc(), Cart.id.desc())
        .limit(1)
    )


def cart_response(session: Session, cart: Cart | None) -> CartResponse:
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


def add_dish_to_cart(session: Session, user_id: UUID, dish_id: str, quantity: int) -> CartResponse:
    """Add a dish using its database price, incrementing any existing line."""
    try:
        lock_user_row(session, user_id)
        dish = session.get(Dish, dish_id)
        if dish is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dish not found")
        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Authenticated user not found")
        validate_dish_for_user(user, dish)

        cart = find_active_cart(session, user_id)
        if cart is None:
            cart = Cart(user_id=user_id, status="ACTIVE")
            session.add(cart)
            session.flush()

        cart_item = session.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        )
        if cart_item is None:
            session.add(
                CartItem(
                    cart_id=cart.id,
                    dish_id=dish.id,
                    quantity=quantity,
                    unit_price=dish.price,
                )
            )
        else:
            cart_item.quantity += quantity
            cart_item.unit_price = dish.price
        invalidate_order_approvals(session, user_id)
        session.commit()
    except Exception:
        session.rollback()
        raise

    return cart_response(session, find_active_cart(session, user_id))


def update_cart_dish_quantity(session: Session, user_id: UUID, dish_id: str, quantity: int) -> CartResponse:
    """Set one active-cart line's quantity after rechecking profile restrictions."""
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity must be a positive integer")
    try:
        lock_user_row(session, user_id)
        row = session.execute(
            select(CartItem, Dish)
            .join(Cart, Cart.id == CartItem.cart_id)
            .join(Dish, Dish.id == CartItem.dish_id)
            .where(Cart.user_id == user_id, Cart.status == "ACTIVE", CartItem.dish_id == dish_id)
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="Cart item not found")
        cart_item, dish = row
        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Authenticated user not found")
        validate_dish_for_user(user, dish)
        cart_item.quantity = quantity
        cart_item.unit_price = dish.price
        invalidate_order_approvals(session, user_id)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return cart_response(session, find_active_cart(session, user_id))


def remove_dish_from_cart(session: Session, user_id: UUID, dish_id: str) -> CartResponse:
    """Remove one dish from only the authenticated user's active cart."""
    try:
        lock_user_row(session, user_id)
        row = session.scalar(
            select(CartItem)
            .join(Cart, Cart.id == CartItem.cart_id)
            .where(Cart.user_id == user_id, Cart.status == "ACTIVE", CartItem.dish_id == dish_id)
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Cart item not found")
        session.delete(row)
        invalidate_order_approvals(session, user_id)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return cart_response(session, find_active_cart(session, user_id))
