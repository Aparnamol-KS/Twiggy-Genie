"""Authenticated MCP wrappers for Twiggy Genie's order operations."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException
from mcp.server import MCPServer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.order_schemas import PlaceOrderRequest
from app.api.routes.orders import (
    cancel_order as cancel_order_route,
    place_order as place_order_route,
    preview_order as preview_order_route,
)
from app.db.models import Order, User
from app.db.session import SessionLocal
from app.mcp.auth import get_current_mcp_user_id


class OrderItemToolResult(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: float
    subtotal: float


class PreviewOrderToolResult(BaseModel):
    success: bool
    error: str | None = None
    error_status: int | None = None
    confirmation_id: UUID | None = None
    expires_at: datetime | None = None
    cart_id: UUID | None = None
    delivery_address: str | None = None
    items: list[OrderItemToolResult] = Field(default_factory=list)
    subtotal: float | None = None
    total: float | None = None
    eta_minutes: int | None = None
    eta_available: bool | None = None


class OrderToolResult(BaseModel):
    success: bool
    error: str | None = None
    error_status: int | None = None
    id: UUID | None = None
    order_number: UUID | None = None
    status: str | None = None
    delivery_address: str | None = None
    total_amount: float | None = None
    eta_minutes: int | None = None
    eta_available: bool | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    items: list[OrderItemToolResult] = Field(default_factory=list)


def _tool_items(items) -> list[OrderItemToolResult]:
    return [
        OrderItemToolResult(
            dish_id=item.dish_id,
            dish_name=item.dish_name,
            quantity=item.quantity,
            unit_price=float(item.unit_price),
            subtotal=float(item.subtotal),
        )
        for item in items
    ]


def _http_error(error: HTTPException) -> dict[str, object]:
    return {"success": False, "error": str(error.detail), "error_status": error.status_code}


def _owned_user(session, user_id: UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Authenticated user not found")
    return user


def _owned_order_details(session, order_id: UUID, user_id: UUID) -> OrderToolResult:
    order = session.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderToolResult(
        success=True,
        id=order.id,
        order_number=order.order_number,
        status=order.status.value,
        delivery_address=order.delivery_address,
        total_amount=float(order.total_amount),
        eta_minutes=order.eta_minutes,
        eta_available=order.eta_minutes is not None,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[
            OrderItemToolResult(
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=float(item.unit_price),
                subtotal=float(item.unit_price * item.quantity),
            )
            for item in order.items
        ],
    )


def register_order_tools(server: MCPServer) -> None:
    """Register preview, placement, tracking, and cancellation tools."""

    @server.tool(
        name="preview_order",
        description="Review the authenticated user's current active cart, authoritative prices, delivery details, and ETA. This creates a preview confirmation but does not place an order. Use it when the user requests a cart/order review or before an order confirmation flow.",
        structured_output=True,
    )
    def preview_order() -> PreviewOrderToolResult:
        """Create a database-backed order preview with item prices and expiry."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                response = preview_order_route(user=_owned_user(session, user_id), session=session)
            except HTTPException as error:
                return PreviewOrderToolResult(**_http_error(error))
            return PreviewOrderToolResult(
                success=True,
                confirmation_id=response.confirmation_id,
                expires_at=response.expires_at,
                cart_id=response.cart_id,
                delivery_address=response.delivery_address,
                items=_tool_items(response.items),
                subtotal=float(response.subtotal),
                total=float(response.total),
                eta_minutes=response.eta_minutes,
                eta_available=response.eta_available,
            )

    @server.tool(
        name="place_order",
        description="Place the authenticated user's order using the unused, unexpired confirmation ID from the latest valid preview, only after the user explicitly confirms in the current turn. Backend validation remains authoritative.",
        structured_output=True,
    )
    def place_order(
        confirmation_id: Annotated[UUID, Field(description="Confirmation ID returned by preview_order.")],
    ) -> OrderToolResult:
        """Place an order only when its preview confirmation and cart snapshot remain valid."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                response = place_order_route(
                    payload=PlaceOrderRequest(confirmation_id=confirmation_id),
                    user=_owned_user(session, user_id),
                    session=session,
                )
            except HTTPException as error:
                return OrderToolResult(**_http_error(error))
            return OrderToolResult(
                success=True,
                id=response.id,
                order_number=response.order_number,
                status=response.status.value,
                delivery_address=response.delivery_address,
                total_amount=float(response.total_amount),
                eta_minutes=response.eta_minutes,
                eta_available=response.eta_available,
                items=_tool_items(response.items),
            )

    @server.tool(
        name="track_order",
        description="Retrieve current status, item snapshots, ETA, and timestamps for the specified order owned by the authenticated user. Use an order ID returned by place_order or supplied by the user.",
        structured_output=True,
    )
    def track_order(
        order_id: Annotated[UUID, Field(description="Order ID returned by place_order.")],
    ) -> OrderToolResult:
        """Return current order status and ETA details without exposing other users' orders."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                return _owned_order_details(session, order_id, user_id)
            except HTTPException as error:
                return OrderToolResult(**_http_error(error))

    @server.tool(
        name="cancel_order",
        description="Cancel the specified order owned by the authenticated user when its lifecycle still permits cancellation (through PREPARING). Use an order ID returned by place_order or supplied by the user.",
        structured_output=True,
    )
    def cancel_order(
        order_id: Annotated[UUID, Field(description="Order ID returned by place_order.")],
    ) -> OrderToolResult:
        """Cancel an order through PREPARING, using the existing REST lifecycle rules."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                cancel_order_route(
                    order_id=order_id,
                    user=_owned_user(session, user_id),
                    session=session,
                )
                return _owned_order_details(session, order_id, user_id)
            except HTTPException as error:
                return OrderToolResult(**_http_error(error))
