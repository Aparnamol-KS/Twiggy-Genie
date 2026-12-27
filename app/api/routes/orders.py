from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import hmac
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user
from app.api.order_schemas import (
    OrderItemResponse,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackingResponse,
    PlaceOrderRequest,
    PreviewItem,
)
from app.core.config import settings
from app.db.models import Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, OrderStatus, User
from app.db.session import get_db
from app.services.eta import calculate_order_eta, select_eta_reference_coordinates
from app.services.cart import validate_dish_for_user


router = APIRouter(prefix="/api/orders", tags=["orders"])

STATUS_TRANSITIONS = {
    OrderStatus.PLACED: OrderStatus.ACCEPTED,
    OrderStatus.ACCEPTED: OrderStatus.PREPARING,
    OrderStatus.PREPARING: OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.OUT_FOR_DELIVERY: OrderStatus.DELIVERED,
}
CANCELLABLE_STATUSES = {
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
}
HIGH_VALUE_THRESHOLD = Decimal("2000.00")


def _as_order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        status=order.status,
        delivery_address=order.delivery_address,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        eta_available=order.eta_minutes is not None,
        items=[
            OrderItemResponse(
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                subtotal=item.unit_price * item.quantity,
            )
            for item in order.items
        ],
    )


def _owned_order(session: Session, order_id: uuid.UUID, user_id: uuid.UUID) -> Order:
    order = session.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


def _lock_user(session: Session, user_id: uuid.UUID) -> None:
    # Cart writes use the same lock so preview and placement see a stable cart.
    session.scalar(select(User.id).where(User.id == user_id).with_for_update())


def _active_cart(session: Session, user_id: uuid.UUID, cart_id: uuid.UUID | None = None) -> Cart | None:
    query = select(Cart).where(Cart.user_id == user_id, Cart.status == "ACTIVE")
    if cart_id is not None:
        query = query.where(Cart.id == cart_id)
    return session.scalar(query.order_by(Cart.created_at.desc(), Cart.id.desc()).limit(1).with_for_update())


def _cart_lines(session: Session, cart_id: uuid.UUID) -> list[tuple[CartItem, Dish]]:
    return list(
        session.execute(
            select(CartItem, Dish)
            .join(Dish, Dish.id == CartItem.dish_id)
            .where(CartItem.cart_id == cart_id)
            .order_by(Dish.id)
            .with_for_update()
        )
    )


def _make_snapshot(cart: Cart, user: User, lines: list[tuple[CartItem, Dish]]) -> dict[str, Any]:
    items = []
    subtotal = Decimal("0.00")
    for cart_item, dish in lines:
        price = Decimal(dish.price)
        line_total = price * cart_item.quantity
        subtotal += line_total
        items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": cart_item.quantity,
                "unit_price": format(price, ".2f"),
                "subtotal": format(line_total, ".2f"),
            }
        )
    delivery_address = user.address or user.city
    return {
        "cart_id": str(cart.id),
        "delivery_address": delivery_address,
        "items": items,
        "subtotal": format(subtotal, ".2f"),
        "total": format(subtotal, ".2f"),
    }


def _preview_response(confirmation: OrderConfirmation, eta_minutes: int | None) -> OrderPreviewResponse:
    snapshot = confirmation.preview_snapshot
    if snapshot is None:
        raise RuntimeError("Order confirmation has no preview snapshot")
    return OrderPreviewResponse(
        confirmation_id=confirmation.confirmation_id,
        expires_at=confirmation.expires_at,
        cart_id=uuid.UUID(snapshot["cart_id"]),
        delivery_address=snapshot["delivery_address"],
        items=[PreviewItem(**item) for item in snapshot["items"]],
        subtotal=Decimal(snapshot["subtotal"]),
        total=Decimal(snapshot["total"]),
        eta_minutes=eta_minutes,
        eta_available=eta_minutes is not None,
    )


def _confirmation_hash(confirmation_id: uuid.UUID) -> str:
    return sha256(confirmation_id.bytes).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _user_order_eta(user: User, lines: list[tuple[CartItem, Dish]]) -> int | None:
    coordinates = select_eta_reference_coordinates(
        user.city,
        user.address,
        user.delivery_latitude,
        user.delivery_longitude,
    )
    latitude, longitude = coordinates if coordinates is not None else (None, None)
    return calculate_order_eta(
        latitude,
        longitude,
        [(dish.restaurant, dish.prep_minutes) for _, dish in lines],
    )


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderPreviewResponse:
    try:
        _lock_user(session, user.id)
        cart = _active_cart(session, user.id)
        if cart is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cart is empty")
        lines = _cart_lines(session, cart.id)
        if not lines:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cart is empty")
        for _, dish in lines:
            validate_dish_for_user(user, dish)

        eta = _user_order_eta(user, lines)

        confirmation_id = uuid.uuid4()
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.order_confirmation_expire_minutes
        )
        confirmation = OrderConfirmation(
            confirmation_id=confirmation_id,
            token_hash=_confirmation_hash(confirmation_id),
            user_id=user.id,
            cart_id=cart.id,
            preview_snapshot=_make_snapshot(cart, user, lines),
            expires_at=expires_at,
        )
        # A new preview replaces every older unused preview and its approval.
        previous = session.scalars(
            select(OrderConfirmation)
            .where(OrderConfirmation.user_id == user.id, OrderConfirmation.consumed_at.is_(None))
            .with_for_update()
        ).all()
        for prior in previous:
            prior.consumed_at = datetime.now(timezone.utc)
            prior.conversational_approved_at = None
        session.add(confirmation)
        session.flush()
        response = _preview_response(confirmation, eta)
        session.commit()
        return response
    except Exception:
        session.rollback()
        raise


def record_conversational_order_approval(
    session: Session, user: User, confirmation_id: uuid.UUID
) -> bool:
    """Trusted in-process approval operation used only by the deterministic agent gate."""
    try:
        _lock_user(session, user.id)
        confirmation = session.scalar(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.confirmation_id == confirmation_id,
                OrderConfirmation.user_id == user.id,
            )
            .with_for_update()
        )
        if confirmation is None or confirmation.consumed_at is not None:
            return False
        if _as_utc(confirmation.expires_at) <= datetime.now(timezone.utc):
            confirmation.conversational_approved_at = None
            session.commit()
            return False
        cart = _active_cart(session, user.id, confirmation.cart_id)
        lines = _cart_lines(session, cart.id) if cart is not None else []
        if not lines or _make_snapshot(cart, user, lines) != confirmation.preview_snapshot:
            confirmation.conversational_approved_at = None
            session.commit()
            return False
        for _, dish in lines:
            validate_dish_for_user(user, dish)
        confirmation.conversational_approved_at = datetime.now(timezone.utc)
        session.commit()
        return True
    except Exception:
        session.rollback()
        raise


@router.post("/{confirmation_id}/approve", status_code=status.HTTP_204_NO_CONTENT)
def approve_website_order(
    confirmation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> None:
    """Record explicit approval from the authenticated website checkout."""
    try:
        _lock_user(session, user.id)
        confirmation = session.scalar(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.confirmation_id == confirmation_id,
                OrderConfirmation.user_id == user.id,
            )
            .with_for_update()
        )
        if confirmation is None:
            raise HTTPException(status_code=404, detail="Confirmation not found")
        if confirmation.consumed_at is not None:
            raise HTTPException(status_code=409, detail="Confirmation was already used")
        if _as_utc(confirmation.expires_at) <= datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Confirmation has expired")
        snapshot = confirmation.preview_snapshot
        if snapshot is None:
            raise HTTPException(status_code=409, detail="Confirmation has no valid preview")

        cart = _active_cart(session, user.id, confirmation.cart_id)
        lines = _cart_lines(session, cart.id) if cart is not None else []
        if not lines or _make_snapshot(cart, user, lines) != snapshot:
            raise HTTPException(status_code=409, detail="Cart changed after preview; request a new preview")
        for _, dish in lines:
            validate_dish_for_user(user, dish)

        confirmation.conversational_approved_at = datetime.now(timezone.utc)
        session.commit()
    except Exception:
        session.rollback()
        raise


@router.post("/{confirmation_id}/confirm-high-value", status_code=status.HTTP_204_NO_CONTENT)
def confirm_high_value_order(
    confirmation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> None:
    """Record a separate authenticated approval after the high total was shown."""
    try:
        _lock_user(session, user.id)
        confirmation = session.scalar(
            select(OrderConfirmation)
            .where(OrderConfirmation.confirmation_id == confirmation_id, OrderConfirmation.user_id == user.id)
            .with_for_update()
        )
        if confirmation is None:
            raise HTTPException(status_code=404, detail="Confirmation not found")
        if confirmation.consumed_at is not None:
            raise HTTPException(status_code=409, detail="Confirmation was already used")
        if _as_utc(confirmation.expires_at) <= datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Confirmation has expired")
        snapshot = confirmation.preview_snapshot
        if snapshot is None or Decimal(snapshot["total"]) <= HIGH_VALUE_THRESHOLD:
            raise HTTPException(status_code=400, detail="This order does not require high-value confirmation")
        cart = _active_cart(session, user.id, confirmation.cart_id)
        lines = _cart_lines(session, cart.id) if cart is not None else []
        if not lines or _make_snapshot(cart, user, lines) != snapshot:
            raise HTTPException(status_code=409, detail="Cart changed after preview; request a new preview")
        for _, dish in lines:
            validate_dish_for_user(user, dish)
        confirmation.high_value_confirmed_at = datetime.now(timezone.utc)
        session.commit()
    except Exception:
        session.rollback()
        raise


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderResponse:
    try:
        _lock_user(session, user.id)
        confirmation = session.scalar(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.confirmation_id == payload.confirmation_id,
                OrderConfirmation.user_id == user.id,
            )
            .with_for_update()
        )
        if confirmation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmation not found")
        if confirmation.consumed_at is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Confirmation was already used")
        if _as_utc(confirmation.expires_at) <= datetime.now(timezone.utc):
            confirmation.conversational_approved_at = None
            session.commit()
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="Confirmation has expired")

        expected_hash = _confirmation_hash(confirmation.confirmation_id)
        if not hmac.compare_digest(confirmation.token_hash, expected_hash):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmation not found")
        if confirmation.preview_snapshot is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Confirmation has no valid preview")

        cart = _active_cart(session, user.id, confirmation.cart_id)
        current_snapshot = None
        if cart is not None:
            lines = _cart_lines(session, cart.id)
            if lines:
                current_snapshot = _make_snapshot(cart, user, lines)

        if current_snapshot != confirmation.preview_snapshot:
            # Invalidate a stale preview so the client must explicitly preview again.
            confirmation.consumed_at = datetime.now(timezone.utc)
            confirmation.conversational_approved_at = None
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cart changed after preview; request a new preview",
            )

        if confirmation.conversational_approved_at is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Explicit confirmation is required after reviewing this order preview",
            )

        for _, dish in lines:
            validate_dish_for_user(user, dish)

        total = Decimal(confirmation.preview_snapshot["total"])
        if total > HIGH_VALUE_THRESHOLD and confirmation.high_value_confirmed_at is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order total exceeds ₹2,000. Review the preview and explicitly confirm the high-value order first",
            )

        snapshot = confirmation.preview_snapshot
        eta = _user_order_eta(user, lines)
        order = Order(
            order_number=uuid.uuid4(),
            user_id=user.id,
            total_amount=Decimal(snapshot["total"]),
            delivery_address=snapshot["delivery_address"],
            status=OrderStatus.PLACED,
            eta_minutes=eta,
        )
        session.add(order)
        session.flush()

        response_items = []
        for item in snapshot["items"]:
            price = Decimal(item["unit_price"])
            quantity = item["quantity"]
            session.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item["dish_id"],
                    dish_name=item["dish_name"],
                    quantity=quantity,
                    unit_price=price,
                )
            )
            response_items.append(
                OrderItemResponse(
                    dish_id=item["dish_id"],
                    dish_name=item["dish_name"],
                    quantity=quantity,
                    unit_price=price,
                    subtotal=price * quantity,
                )
            )

        session.flush()
        consumed = session.execute(
            update(OrderConfirmation)
            .where(
                OrderConfirmation.id == confirmation.id,
                OrderConfirmation.user_id == user.id,
                OrderConfirmation.consumed_at.is_(None),
                OrderConfirmation.expires_at > datetime.now(timezone.utc),
            )
            .values(consumed_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
        )
        if consumed.rowcount != 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Confirmation was already used")
        session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        response = OrderResponse(
            id=order.id,
            order_number=order.order_number,
            status=order.status,
            delivery_address=order.delivery_address,
            total_amount=order.total_amount,
            eta_minutes=order.eta_minutes,
            eta_available=order.eta_minutes is not None,
            items=response_items,
        )
        session.commit()
        return response
    except Exception:
        session.rollback()
        raise


@router.get("", response_model=list[OrderResponse])
def order_history(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> list[OrderResponse]:
    orders = session.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    ).all()
    return [_as_order_response(order) for order in orders]


@router.get("/{order_id}/track", response_model=OrderTrackingResponse)
def track_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderTrackingResponse:
    order = session.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return OrderTrackingResponse(
        id=order.id,
        status=order.status,
        eta_minutes=order.eta_minutes,
        eta_available=order.eta_minutes is not None,
    )


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderResponse:
    order = session.scalar(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return _as_order_response(order)


@router.post("/{order_id}/advance", response_model=OrderTrackingResponse)
def advance_order_status(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderTrackingResponse:
    try:
        order = _owned_order(session, order_id, user.id)
        next_status = STATUS_TRANSITIONS.get(order.status)
        if next_status is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order cannot advance from its current status")
        order.status = next_status
        session.commit()
        return OrderTrackingResponse(
            id=order.id, status=order.status, eta_minutes=order.eta_minutes,
            eta_available=order.eta_minutes is not None,
        )
    except Exception:
        session.rollback()
        raise


@router.post("/{order_id}/cancel", response_model=OrderTrackingResponse)
def cancel_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrderTrackingResponse:
    try:
        order = _owned_order(session, order_id, user.id)
        if order.status not in CANCELLABLE_STATUSES:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order can no longer be cancelled")
        order.status = OrderStatus.CANCELLED
        session.commit()
        return OrderTrackingResponse(
            id=order.id, status=order.status, eta_minutes=order.eta_minutes,
            eta_available=order.eta_minutes is not None,
        )
    except Exception:
        session.rollback()
        raise
