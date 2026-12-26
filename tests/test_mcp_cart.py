from decimal import Decimal
from uuid import uuid4

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Cart, CartItem, Diet, Dish, Restaurant, User
from app.mcp.auth import _current_mcp_user_id
from app.mcp.server import create_mcp_server


@pytest.fixture
def mcp_cart(monkeypatch: pytest.MonkeyPatch):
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
        session.add_all(
            [
                User(id=user_a_id, diet=Diet.VEG, allergens=[], city="Pune"),
                User(id=user_b_id, diet=Diet.JAIN, allergens=[], city="Mumbai"),
                Restaurant(
                    id="R001", name="Test Restaurant", city="Pune", cuisine="Indian",
                    description="Test", latitude=Decimal("18.520000"), longitude=Decimal("73.850000"),
                    rating=Decimal("4.5"), open_hours="10:00-22:00", is_open=True, price_band=2,
                ),
                Dish(
                    id="D0001", restaurant_id="R001", name="Test Dosa", veg_type="veg",
                    jain_friendly=True, spice_level=2, allergens=["gluten"],
                    price=Decimal("10.25"), prep_minutes=10, rating=Decimal("4.2"),
                ),
            ]
        )
        session.commit()

    import app.mcp.tools.cart as cart_tools

    monkeypatch.setattr(cart_tools, "SessionLocal", factory)
    server, _ = create_mcp_server()
    yield server, factory, user_a_id, user_b_id
    engine.dispose()


async def _call(server, user_id, name: str, arguments: dict | None = None):
    token = _current_mcp_user_id.set(user_id)
    try:
        return await server.call_tool(name, arguments or {})
    finally:
        _current_mcp_user_id.reset(token)


def _invoke(server, user_id, name: str, arguments: dict | None = None):
    return anyio.run(_call, server, user_id, name, arguments)


def _body(result):
    return result.structured_content


def test_cart_tools_are_registered(mcp_cart) -> None:
    server, _, _, _ = mcp_cart
    tools = anyio.run(server.list_tools)

    assert {tool.name for tool in tools} >= {"add_to_cart", "view_cart", "update_cart_item", "remove_from_cart"}
    add_schema = next(tool.input_schema["properties"] for tool in tools if tool.name == "add_to_cart")
    assert set(add_schema) == {"dish_id", "quantity"}
    assert add_schema["quantity"]["minimum"] == 1
    by_name = {tool.name: tool for tool in tools}
    assert "added to any existing line quantity" in by_name["add_to_cart"].description
    assert "exactly the requested positive quantity" in by_name["update_cart_item"].description


def test_adding_dish_uses_database_price_and_same_dish_increments_quantity(mcp_cart) -> None:
    server, factory, user_a_id, _ = mcp_cart

    first = _body(_invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2}))
    second = _body(_invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": 3}))

    assert first["success"] is True
    assert first["items"][0]["unit_price"] == 10.25
    assert second["items"][0]["quantity"] == 5
    assert second["items"][0]["subtotal"] == 51.25
    assert second["total"] == 51.25
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Cart)) == 1
        assert session.scalar(select(func.count()).select_from(CartItem)) == 1


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_add_to_cart_rejects_nonpositive_or_noninteger_quantity(mcp_cart, quantity) -> None:
    server, _, user_a_id, _ = mcp_cart

    with pytest.raises(ToolError, match="Error executing tool"):
        _invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": quantity})


def test_add_to_cart_reports_nonexistent_dish(mcp_cart) -> None:
    server, _, user_a_id, _ = mcp_cart

    result = _body(_invoke(server, user_a_id, "add_to_cart", {"dish_id": "D9999", "quantity": 1}))

    assert result["success"] is False
    assert result["error"] == "Dish not found"
    assert result["items"] == []


def test_view_cart_returns_clear_empty_and_populated_results(mcp_cart) -> None:
    server, _, user_a_id, _ = mcp_cart

    empty = _body(_invoke(server, user_a_id, "view_cart"))
    assert empty["success"] is True
    assert empty["empty"] is True
    assert empty["items"] == []
    assert empty["total"] == 0.0

    _invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    populated = _body(_invoke(server, user_a_id, "view_cart"))
    assert populated["empty"] is False
    assert populated["items"] == [
        {"dish_id": "D0001", "name": "Test Dosa", "quantity": 2, "unit_price": 10.25, "subtotal": 20.5}
    ]
    assert populated["subtotal"] == populated["total"] == 20.5


def test_users_cannot_view_or_modify_each_others_cart(mcp_cart) -> None:
    server, factory, user_a_id, user_b_id = mcp_cart

    _invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    user_b_empty = _body(_invoke(server, user_b_id, "view_cart"))
    _invoke(server, user_b_id, "add_to_cart", {"dish_id": "D0001", "quantity": 7})
    user_a_cart = _body(_invoke(server, user_a_id, "view_cart"))
    user_b_cart = _body(_invoke(server, user_b_id, "view_cart"))

    assert user_b_empty["items"] == []
    assert user_a_cart["items"][0]["quantity"] == 2
    assert user_b_cart["items"][0]["quantity"] == 7
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Cart)) == 2


def test_cart_tools_require_authenticated_request_context(mcp_cart) -> None:
    server, _, _, _ = mcp_cart

    with pytest.raises(UnexpectedToolError):
        anyio.run(server.call_tool, "view_cart", {})


def test_mcp_add_enforces_allergen_profile(mcp_cart) -> None:
    server, factory, user_id, _ = mcp_cart
    with factory() as session:
        session.get(User, user_id).allergens = ["gluten"]
        session.commit()
    result = _body(_invoke(server, user_id, "add_to_cart", {"dish_id": "D0001", "quantity": 1}))
    assert result["success"] is False
    assert "allergen" in result["error"].lower()


def test_update_cart_item_sets_quantity_in_both_directions(mcp_cart) -> None:
    server, _, user_id, _ = mcp_cart
    _invoke(server, user_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    lower = _body(_invoke(server, user_id, "update_cart_item", {"dish_id": "D0001", "quantity": 1}))
    assert lower["success"] is True and lower["items"][0]["quantity"] == 1
    higher = _body(_invoke(server, user_id, "update_cart_item", {"dish_id": "D0001", "quantity": 3}))
    assert higher["success"] is True and higher["items"][0]["quantity"] == 3
    assert higher["total"] == 30.75


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True, "2"])
def test_update_cart_item_rejects_invalid_quantities(mcp_cart, quantity) -> None:
    server, _, user_id, _ = mcp_cart
    with pytest.raises(ToolError, match="Error executing tool"):
        _invoke(server, user_id, "update_cart_item", {"dish_id": "D0001", "quantity": quantity})


def test_remove_from_cart_removes_only_requested_item_and_reports_missing(mcp_cart) -> None:
    server, _, user_id, _ = mcp_cart
    _invoke(server, user_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    removed = _body(_invoke(server, user_id, "remove_from_cart", {"dish_id": "D0001"}))
    assert removed["success"] is True and removed["empty"] is True and removed["items"] == []
    missing = _body(_invoke(server, user_id, "remove_from_cart", {"dish_id": "D0001"}))
    assert missing["success"] is False and missing["error"] == "Cart item not found"


def test_cart_update_and_remove_are_user_isolated(mcp_cart) -> None:
    server, _, user_a_id, user_b_id = mcp_cart
    _invoke(server, user_a_id, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    denied_update = _body(_invoke(server, user_b_id, "update_cart_item", {"dish_id": "D0001", "quantity": 8}))
    denied_remove = _body(_invoke(server, user_b_id, "remove_from_cart", {"dish_id": "D0001"}))
    assert denied_update["success"] is False and denied_update["error"] == "Cart item not found"
    assert denied_remove["success"] is False and denied_remove["error"] == "Cart item not found"
    assert _body(_invoke(server, user_a_id, "view_cart"))["items"][0]["quantity"] == 2


@pytest.mark.parametrize("diet,allergens", [(Diet.JAIN, []), (Diet.VEG, ["gluten"])])
def test_update_cart_item_rechecks_diet_and_allergen_restrictions(mcp_cart, diet, allergens) -> None:
    server, factory, user_id, _ = mcp_cart
    _invoke(server, user_id, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    with factory() as session:
        user = session.get(User, user_id)
        user.diet = diet
        user.allergens = allergens
        if diet == Diet.JAIN:
            session.get(Dish, "D0001").jain_friendly = False
        session.commit()
    result = _body(_invoke(server, user_id, "update_cart_item", {"dish_id": "D0001", "quantity": 2}))
    assert result["success"] is False
    assert any(word in result["error"].lower() for word in ("dietary", "jain", "allergen"))
