from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from sqlalchemy import func, select
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, CartItem, Diet, Dish, Order, OrderConfirmation, OrderStatus, Restaurant, User
from app.mcp.auth import _current_mcp_user_id
from app.mcp.server import create_mcp_server
from app.services.cart import add_dish_to_cart
from app.api.routes.orders import record_conversational_order_approval


@pytest.fixture
def mcp_orders(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    user_a_id = uuid4()
    user_b_id = uuid4()
    with factory() as session:
        user_a = User(id=user_a_id, diet=Diet.VEG, allergens=[], city="Pune", address="A address")
        user_b = User(id=user_b_id, diet=Diet.JAIN, allergens=[], city="Mumbai", address="B address")
        restaurant = Restaurant(
            id="R001", name="Test Restaurant", city="Pune", cuisine="Indian", description="Test",
            latitude=Decimal("18.520000"), longitude=Decimal("73.850000"), rating=Decimal("4.5"),
            open_hours="10:00-22:00", is_open=True, price_band=2,
        )
        session.add_all([user_a, user_b, restaurant])
        session.flush()
        session.add(
            Dish(
                id="D0001", restaurant_id="R001", name="Test Dosa", veg_type="veg",
                jain_friendly=True, spice_level=2, allergens=["gluten"],
                price=Decimal("10.25"), prep_minutes=10, rating=Decimal("4.2"),
            )
        )
        session.commit()

    import app.mcp.tools.orders as order_tools

    monkeypatch.setattr(order_tools, "SessionLocal", factory)
    monkeypatch.setattr(settings, "order_confirmation_expire_minutes", 10)
    server, _ = create_mcp_server()
    yield server, factory, user_a_id, user_b_id
    engine.dispose()


async def _call(server, user_id, name: str, arguments: dict | None = None):
    context_token = _current_mcp_user_id.set(user_id)
    try:
        return await server.call_tool(name, arguments or {})
    finally:
        _current_mcp_user_id.reset(context_token)


def _invoke(server, user_id, name: str, arguments: dict | None = None):
    return anyio.run(_call, server, user_id, name, arguments)


def _body(result):
    return result.structured_content


def _add_cart_item(factory, user_id, quantity: int = 2) -> None:
    with factory() as session:
        add_dish_to_cart(session, user_id, "D0001", quantity)


def _preview(server, user_id) -> dict:
    return _body(_invoke(server, user_id, "preview_order"))


def _approve(factory, user_id, confirmation_id: str) -> None:
    with factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        assert record_conversational_order_approval(session, user, UUID(confirmation_id)) is True


def test_order_tools_are_registered(mcp_orders) -> None:
    server, _, _, _ = mcp_orders
    tools = anyio.run(server.list_tools)

    assert {tool.name for tool in tools} >= {"preview_order", "place_order", "track_order", "cancel_order"}
    place_schema = next(tool.input_schema for tool in tools if tool.name == "place_order")
    assert place_schema["required"] == ["confirmation_id"]
    by_name = {tool.name: tool for tool in tools}
    assert "does not place an order" in by_name["preview_order"].description
    assert "explicitly confirms in the current turn" in by_name["place_order"].description


def test_mcp_cannot_bypass_high_value_confirmation(mcp_orders) -> None:
    server, factory, user_id, _ = mcp_orders
    with factory() as session:
        session.get(Dish, "D0001").price = Decimal("2000.01")
        session.commit()
    _add_cart_item(factory, user_id, 1)
    preview = _preview(server, user_id)
    first = _body(_invoke(server, user_id, "place_order", {"confirmation_id": preview["confirmation_id"]}))
    second = _body(_invoke(server, user_id, "place_order", {"confirmation_id": preview["confirmation_id"]}))
    assert first["success"] is False and first["error_status"] == 409
    assert second["success"] is False and second["error_status"] == 409


def test_preview_and_place_order_succeed_and_preserve_snapshots(mcp_orders) -> None:
    server, factory, user_a_id, _ = mcp_orders
    _add_cart_item(factory, user_a_id)

    preview = _preview(server, user_a_id)
    _approve(factory, user_a_id, preview["confirmation_id"])
    assert preview["success"] is True
    assert preview["confirmation_id"]
    assert preview["expires_at"]
    assert preview["items"][0]["dish_id"] == "D0001"
    assert preview["items"][0]["quantity"] == 2
    assert preview["items"][0]["unit_price"] == 10.25
    assert preview["total"] == 20.5
    assert preview["eta_minutes"] is None
    assert preview["eta_available"] is False

    placed = _body(
        _invoke(server, user_a_id, "place_order", {"confirmation_id": preview["confirmation_id"]})
    )
    assert placed["success"] is True
    assert placed["status"] == "PLACED"
    assert placed["total_amount"] == 20.5
    assert placed["eta_available"] is False
    assert placed["items"][0]["unit_price"] == 10.25
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 1
        assert session.scalar(select(func.count()).select_from(CartItem)) == 0
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.consumed_at is not None


def test_preview_of_empty_cart_returns_clear_error(mcp_orders) -> None:
    server, _, user_a_id, _ = mcp_orders

    result = _body(_invoke(server, user_a_id, "preview_order"))

    assert result["success"] is False
    assert result["error"] == "Cart is empty"
    assert result["error_status"] == 400


def test_place_order_requires_confirmation_id(mcp_orders) -> None:
    server, _, user_a_id, _ = mcp_orders

    with pytest.raises(ToolError, match="confirmation_id"):
        _invoke(server, user_a_id, "place_order")
    with pytest.raises(ToolError, match="confirmation_id"):
        _invoke(server, user_a_id, "place_order", {"confirmation_id": "not-a-uuid"})


def test_invalid_expired_and_reused_confirmations_are_rejected(mcp_orders) -> None:
    server, factory, user_a_id, _ = mcp_orders
    invalid_id = str(uuid4())
    invalid = _body(_invoke(server, user_a_id, "place_order", {"confirmation_id": invalid_id}))
    assert invalid["success"] is False and invalid["error_status"] == 404

    _add_cart_item(factory, user_a_id)
    expired_preview = _preview(server, user_a_id)
    with factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()
    expired = _body(
        _invoke(server, user_a_id, "place_order", {"confirmation_id": expired_preview["confirmation_id"]})
    )
    assert expired["success"] is False and expired["error_status"] == 410

    with factory() as session:
        session.delete(session.scalar(select(OrderConfirmation)))
        session.commit()
    fresh_preview = _preview(server, user_a_id)
    _approve(factory, user_a_id, fresh_preview["confirmation_id"])
    payload = {"confirmation_id": fresh_preview["confirmation_id"]}
    first = _body(_invoke(server, user_a_id, "place_order", payload))
    second = _body(_invoke(server, user_a_id, "place_order", payload))
    assert first["success"] is True
    assert second["success"] is False and second["error_status"] == 409


def test_cart_changed_after_preview_is_rejected(mcp_orders) -> None:
    server, factory, user_a_id, _ = mcp_orders
    _add_cart_item(factory, user_a_id, 1)
    preview = _preview(server, user_a_id)
    _add_cart_item(factory, user_a_id, 1)

    result = _body(_invoke(server, user_a_id, "place_order", {"confirmation_id": preview["confirmation_id"]}))

    assert result["success"] is False
    assert result["error_status"] == 409
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 0


def test_tracking_is_owned_and_returns_items_eta_and_timestamps(mcp_orders) -> None:
    server, factory, user_a_id, user_b_id = mcp_orders
    _add_cart_item(factory, user_a_id)
    preview = _preview(server, user_a_id)
    _approve(factory, user_a_id, preview["confirmation_id"])
    placed = _body(_invoke(server, user_a_id, "place_order", {"confirmation_id": preview["confirmation_id"]}))

    tracked = _body(_invoke(server, user_a_id, "track_order", {"order_id": placed["id"]}))
    other_user = _body(_invoke(server, user_b_id, "track_order", {"order_id": placed["id"]}))

    assert tracked["success"] is True
    assert tracked["status"] == "PLACED"
    assert tracked["items"][0]["dish_name"] == "Test Dosa"
    assert tracked["eta_available"] is False
    assert tracked["created_at"] and tracked["updated_at"]
    assert other_user["success"] is False and other_user["error_status"] == 404


@pytest.mark.parametrize("tool_name", ["track_order", "cancel_order"])
def test_order_id_inputs_are_validated(mcp_orders, tool_name: str) -> None:
    server, _, user_a_id, _ = mcp_orders

    with pytest.raises(ToolError, match="order_id"):
        _invoke(server, user_a_id, tool_name, {"order_id": "not-a-uuid"})


def test_cancellation_uses_existing_allowed_statuses(mcp_orders) -> None:
    server, factory, user_a_id, _ = mcp_orders
    _add_cart_item(factory, user_a_id)
    preview = _preview(server, user_a_id)
    _approve(factory, user_a_id, preview["confirmation_id"])
    placed = _body(_invoke(server, user_a_id, "place_order", {"confirmation_id": preview["confirmation_id"]}))

    cancelled = _body(_invoke(server, user_a_id, "cancel_order", {"order_id": placed["id"]}))
    assert cancelled["success"] is True
    assert cancelled["status"] == "CANCELLED"

    _add_cart_item(factory, user_a_id)
    next_preview = _preview(server, user_a_id)
    _approve(factory, user_a_id, next_preview["confirmation_id"])
    next_order = _body(
        _invoke(server, user_a_id, "place_order", {"confirmation_id": next_preview["confirmation_id"]})
    )
    with factory() as session:
        order = session.get(Order, UUID(next_order["id"]))
        assert order is not None
        order.status = OrderStatus.OUT_FOR_DELIVERY
        session.commit()
    late_cancel = _body(_invoke(server, user_a_id, "cancel_order", {"order_id": next_order["id"]}))
    assert late_cancel["success"] is False
    assert late_cancel["error_status"] == 409


def test_other_user_cannot_use_confirmation_or_cancel_order(mcp_orders) -> None:
    server, factory, user_a_id, user_b_id = mcp_orders
    _add_cart_item(factory, user_a_id)
    preview = _preview(server, user_a_id)

    cross_user_place = _body(
        _invoke(server, user_b_id, "place_order", {"confirmation_id": preview["confirmation_id"]})
    )
    assert cross_user_place["success"] is False and cross_user_place["error_status"] == 404

    _approve(factory, user_a_id, preview["confirmation_id"])
    placed = _body(
        _invoke(server, user_a_id, "place_order", {"confirmation_id": preview["confirmation_id"]})
    )
    cross_user_cancel = _body(_invoke(server, user_b_id, "cancel_order", {"order_id": placed["id"]}))
    assert cross_user_cancel["success"] is False and cross_user_cancel["error_status"] == 404


@pytest.mark.parametrize("tool_name", ["preview_order", "place_order", "track_order", "cancel_order"])
def test_order_tools_require_authenticated_context(mcp_orders, tool_name: str) -> None:
    server, _, _, _ = mcp_orders
    arguments = {} if tool_name == "preview_order" else {"order_id": str(uuid4())}
    if tool_name == "place_order":
        arguments = {"confirmation_id": str(uuid4())}

    with pytest.raises(UnexpectedToolError):
        anyio.run(server.call_tool, tool_name, arguments)
