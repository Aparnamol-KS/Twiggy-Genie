"""Authenticated active-cart MCP tools."""

from typing import Annotated

from fastapi import HTTPException
from mcp.server import MCPServer
from pydantic import BaseModel, Field

from app.db.session import SessionLocal
from app.mcp.auth import get_current_mcp_user_id
from app.services.cart import (
    add_dish_to_cart,
    cart_response,
    find_active_cart,
    remove_dish_from_cart,
    update_cart_dish_quantity,
)


class CartLineResult(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    subtotal: float


class CartToolResult(BaseModel):
    success: bool
    error: str | None = None
    empty: bool
    cart_id: str | None = None
    items: list[CartLineResult] = Field(default_factory=list)
    subtotal: float
    total: float


def _cart_result(cart) -> CartToolResult:
    return CartToolResult(
        success=True,
        empty=not cart.items,
        cart_id=str(cart.cart_id) if cart.cart_id is not None else None,
        items=[
            CartLineResult(
                dish_id=item.dish_id,
                name=item.name,
                quantity=item.quantity,
                unit_price=float(item.unit_price),
                subtotal=float(item.subtotal),
            )
            for item in cart.items
        ],
        subtotal=float(cart.subtotal),
        total=float(cart.total),
    )


def _cart_error(session, user_id, error: HTTPException) -> CartToolResult:
    """Report a cart mutation error alongside the user's current cart state."""
    result = _cart_result(cart_response(session, find_active_cart(session, user_id)))
    result.success = False
    result.error = str(error.detail)
    return result


def register_cart_tools(server: MCPServer) -> None:
    """Register active-cart tools on a fresh MCP server."""

    @server.tool(
        name="add_to_cart",
        description="Add the given positive quantity of a dish, identified by its actual D#### menu ID, to the authenticated user's active cart using the database price. This quantity is added to any existing line quantity; it does not set the line to an exact quantity. Dietary and allergen restrictions are enforced.",
        structured_output=True,
    )
    def add_to_cart(
        dish_id: Annotated[str, Field(pattern=r"^D\d{4}$")],
        quantity: Annotated[int, Field(strict=True, ge=1)],
    ) -> CartToolResult:
        """Add a positive quantity; repeated additions increment the existing cart line."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                cart = add_dish_to_cart(session, user_id, dish_id, quantity)
            except HTTPException as error:
                return CartToolResult(
                    success=False,
                    error=str(error.detail),
                    empty=True,
                    subtotal=0.0,
                    total=0.0,
                )
            return _cart_result(cart)

    @server.tool(
        name="view_cart",
        description="Read the authenticated user's current active cart, item subtotals, and totals when needed to answer a cart question. Does not change the cart.",
        structured_output=True,
    )
    def view_cart() -> CartToolResult:
        """Return only the active cart that belongs to the authenticated user."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            cart = cart_response(session, find_active_cart(session, user_id))
            return _cart_result(cart)

    @server.tool(
        name="update_cart_item",
        description="Set one existing active-cart dish, identified by its actual D#### dish ID, to exactly the requested positive quantity. Use this to change the final count; unlike add_to_cart, it does not add that many more items. Dietary and allergen restrictions are checked again.",
        structured_output=True,
    )
    def update_cart_item(
        dish_id: Annotated[str, Field(pattern=r"^D\d{4}$")],
        quantity: Annotated[int, Field(strict=True, ge=1)],
    ) -> CartToolResult:
        """Set one existing line's quantity and return the updated cart."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                cart = update_cart_dish_quantity(session, user_id, dish_id, quantity)
            except HTTPException as error:
                return _cart_error(session, user_id, error)
            return _cart_result(cart)

    @server.tool(
        name="remove_from_cart",
        description="Delete the specified dish line from the authenticated user's active cart. Use this when the user asks to remove an item; this is not a quantity update and quantity cannot be set to zero.",
        structured_output=True,
    )
    def remove_from_cart(
        dish_id: Annotated[str, Field(pattern=r"^D\d{4}$")],
    ) -> CartToolResult:
        """Remove one existing line and return the updated cart."""
        user_id = get_current_mcp_user_id()
        with SessionLocal() as session:
            try:
                cart = remove_dish_from_cart(session, user_id, dish_id)
            except HTTPException as error:
                return _cart_error(session, user_id, error)
            return _cart_result(cart)
