from decimal import Decimal
from uuid import uuid4

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Diet, Dish, Restaurant, User
from app.mcp.auth import _current_mcp_user_id
from app.mcp.server import create_mcp_server


@pytest.fixture
def mcp_discovery(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    user_id = uuid4()
    with factory() as session:
        session.add(User(id=user_id, diet=Diet.VEG, allergens=[], city="Pune"))
        session.add_all(
            [
                Restaurant(
                    id="R001", name="Chaat Hub", city="Pune", cuisine="Indian",
                    description="Local chaat", latitude=Decimal("18.520000"),
                    longitude=Decimal("73.850000"), rating=Decimal("4.5"),
                    open_hours="10:00-22:00", is_open=True, price_band=2,
                ),
                Restaurant(
                    id="R002", name="Dosa House", city="Bengaluru", cuisine="South Indian",
                    description="Dosa and more", latitude=Decimal("13.042210"),
                    longitude=Decimal("77.613550"), rating=Decimal("3.8"),
                    open_hours="09:00-21:00", is_open=False, price_band=3,
                ),
            ]
        )
        session.add_all(
            [
                Dish(
                    id="D0001", restaurant_id="R001", name="Mysore Masala Dosa",
                    veg_type="veg", jain_friendly=False, spice_level=4, allergens=["gluten"],
                    price=Decimal("343.00"), prep_minutes=10, rating=Decimal("4.1"),
                ),
                Dish(
                    id="D0002", restaurant_id="R001", name="Rava Upma", veg_type="veg",
                    jain_friendly=True, spice_level=0, allergens=[], price=Decimal("120.00"),
                    prep_minutes=15, rating=Decimal("4.6"),
                ),
                Dish(
                    id="D0003", restaurant_id="R002", name="Plain Dosa", veg_type="veg",
                    jain_friendly=True, spice_level=1, allergens=[], price=Decimal("90.00"),
                    prep_minutes=12, rating=Decimal("3.9"),
                ),
            ]
        )
        session.commit()

    import app.mcp.tools.discovery as discovery_tools

    monkeypatch.setattr(discovery_tools, "SessionLocal", factory)
    server, _ = create_mcp_server()
    yield server, user_id
    engine.dispose()


async def _call_tool(server, user_id, name: str, arguments: dict):
    context_token = _current_mcp_user_id.set(user_id)
    try:
        return await server.call_tool(name, arguments)
    finally:
        _current_mcp_user_id.reset(context_token)


def _call(server, user_id, name: str, arguments: dict):
    return anyio.run(_call_tool, server, user_id, name, arguments)


def _structured(result):
    return result.structured_content


def test_discovery_tools_are_registered_with_typed_input_and_output_schemas(mcp_discovery) -> None:
    server, _ = mcp_discovery
    tools = anyio.run(server.list_tools)
    by_name = {tool.name: tool for tool in tools}

    assert {"search_restaurants", "get_menu"}.issubset(by_name)
    search_schema = by_name["search_restaurants"].input_schema["properties"]
    assert search_schema["price_band"]["anyOf"][0]["minimum"] == 1
    assert search_schema["limit"]["default"] == 50
    assert by_name["get_menu"].input_schema["properties"]["restaurant_id"]["pattern"] == r"^R\d{3}$"
    assert by_name["get_menu"].output_schema is not None
    assert "when the user needs discovery" in by_name["search_restaurants"].description
    assert "do not repeat a search" in by_name["search_restaurants"].description
    assert "before choosing a dish" in by_name["get_menu"].description


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"name": "chaat"}, ["R001"]),
        ({"city": "Bengaluru"}, ["R002"]),
        ({"cuisine": "South Indian"}, ["R002"]),
        ({"is_open": False}, ["R002"]),
        ({"price_band": 2}, ["R001"]),
        ({"min_rating": 4.0}, ["R001"]),
        ({"city": "Pune", "cuisine": "Indian", "is_open": True, "price_band": 2, "min_rating": 4.2}, ["R001"]),
        ({"city": "Delhi"}, []),
    ],
)
def test_search_restaurants_filters_and_empty_results(mcp_discovery, arguments: dict, expected: list[str]) -> None:
    server, user_id = mcp_discovery
    result = _call(server, user_id, "search_restaurants", arguments)

    assert result.is_error is not True
    body = _structured(result)
    assert body["success"] is True
    assert [restaurant["id"] for restaurant in body["restaurants"]] == expected


def test_search_restaurants_supports_limit_and_offset(mcp_discovery) -> None:
    server, user_id = mcp_discovery
    result = _call(server, user_id, "search_restaurants", {"limit": 1, "offset": 1})

    assert [row["id"] for row in _structured(result)["restaurants"]] == ["R002"]


def test_get_menu_returns_diet_allergen_and_preparation_details(mcp_discovery) -> None:
    server, user_id = mcp_discovery
    result = _call(server, user_id, "get_menu", {"restaurant_id": "R001"})

    body = _structured(result)
    assert body["success"] is True
    assert body["restaurant"]["id"] == "R001"
    assert [dish["id"] for dish in body["dishes"]] == ["D0001", "D0002"]
    assert body["dishes"][0] == {
        "id": "D0001", "name": "Mysore Masala Dosa", "price": 343.0,
        "veg_type": "veg", "jain_friendly": False, "spice_level": 4,
        "allergens": ["gluten"], "prep_minutes": 10, "rating": 4.1,
    }


def test_get_menu_reports_nonexistent_restaurant(mcp_discovery) -> None:
    server, user_id = mcp_discovery
    result = _call(server, user_id, "get_menu", {"restaurant_id": "R999"})

    assert _structured(result) == {
        "success": False, "error": "Restaurant not found", "restaurant": None, "dishes": [],
    }


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_menu", {"restaurant_id": "invalid"}),
        ("search_restaurants", {"price_band": 5}),
        ("search_restaurants", {"min_rating": 5.1}),
        ("search_restaurants", {"limit": 0}),
        ("search_restaurants", {"offset": -1}),
        ("search_restaurants", {"name": ""}),
    ],
)
def test_invalid_tool_inputs_return_mcp_errors(mcp_discovery, name: str, arguments: dict) -> None:
    server, user_id = mcp_discovery

    with pytest.raises(ToolError, match="Error executing tool"):
        _call(server, user_id, name, arguments)


def test_tool_calls_require_an_authenticated_request_context(mcp_discovery) -> None:
    server, _ = mcp_discovery
    with pytest.raises(UnexpectedToolError):
        anyio.run(server.call_tool, "search_restaurants", {})
