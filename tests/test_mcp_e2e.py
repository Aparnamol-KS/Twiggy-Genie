"""Protocol-level MCP checks over ASGI using the official SDK client."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import anyio
import httpx2
import jwt
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.core.config import settings
from app.db.models import Base, Dish, Restaurant
from app.main import app


@pytest.fixture
def mcp_protocol_environment(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as session:
        session.add(
            Restaurant(
                id="R001", name="Protocol Test Chaat", city="Bengaluru", cuisine="Indian",
                description="Test restaurant", latitude=Decimal("12.971600"),
                longitude=Decimal("77.594600"), rating=Decimal("4.7"),
                open_hours="10:00-22:00", is_open=True, price_band=2,
            )
        )
        session.flush()
        session.add(
            Dish(
                id="D0001", restaurant_id="R001", name="Protocol Test Dosa", veg_type="veg",
                jain_friendly=True, spice_level=2, allergens=["gluten"], price=Decimal("85.50"),
                prep_minutes=12, rating=Decimal("4.6"),
            )
        )
        session.commit()

    def override_get_db():
        session: Session = factory()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(settings, "jwt_secret_key", "mcp-protocol-test-secret-long-enough-123456")
    monkeypatch.setattr("app.mcp.auth.SessionLocal", factory)
    monkeypatch.setattr("app.mcp.tools.discovery.SessionLocal", factory)
    monkeypatch.setattr("app.mcp.tools.cart.SessionLocal", factory)
    monkeypatch.setattr("app.mcp.tools.orders.SessionLocal", factory)
    app.dependency_overrides[get_db] = override_get_db
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


def test_authenticated_mcp_protocol_and_complete_order_workflow(mcp_protocol_environment) -> None:
    anyio.run(_run_protocol_workflow, mcp_protocol_environment)


async def _run_protocol_workflow(factory) -> None:
    async with app.router.lifespan_context(app):
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url="http://localhost:8000") as http:
            # The actual mounted endpoint rejects requests without a valid bearer token.
            assert (await http.get("/mcp")).status_code == 401
            assert (await http.get("/mcp", headers={"Authorization": "Bearer invalid"})).status_code == 401
            expired = jwt.encode(
                {
                    "sub": "00000000-0000-0000-0000-000000000001",
                    "iat": datetime.now(timezone.utc) - timedelta(hours=1),
                    "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
                },
                settings.jwt_secret_key,
                algorithm="HS256",
            )
            assert (await http.get("/mcp", headers={"Authorization": f"Bearer {expired}"})).status_code == 401

            evaluator = await http.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            )
            second_evaluator = await http.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": [], "city": "Pune", "budget": 500},
            )
            assert evaluator.status_code == second_evaluator.status_code == 200
            token_a = evaluator.json()["token"]
            token_b = second_evaluator.json()["token"]

            async def connect(token: str):
                authenticated_http = httpx2.AsyncClient(
                    transport=transport,
                    base_url="http://localhost:8000",
                    headers={"Authorization": f"Bearer {token}"},
                )
                return authenticated_http, Client(
                    streamable_http_client("http://localhost:8000/mcp", http_client=authenticated_http)
                )

            http_a, client_a = await connect(token_a)
            async with http_a:
                async with client_a:
                    tools_result = await client_a.list_tools()
                    tools = tools_result.tools
                    expected_names = {
                        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
                        "update_cart_item", "remove_from_cart",
                        "preview_order", "place_order", "track_order", "cancel_order",
                    }
                    assert {tool.name for tool in tools} == expected_names
                    assert all(
                        tool.description and tool.input_schema is not None and tool.output_schema is not None
                        for tool in tools
                    )

                    search = (await client_a.call_tool("search_restaurants", {"city": "Bengaluru"})).structured_content
                    assert search["success"] is True
                    assert [restaurant["id"] for restaurant in search["restaurants"]] == ["R001"]

                    menu = (await client_a.call_tool("get_menu", {"restaurant_id": "R001"})).structured_content
                    assert menu["success"] is True
                    assert menu["dishes"][0]["id"] == "D0001"

                    invalid_tool_input = await client_a.call_tool("get_menu", {"restaurant_id": "bad"})
                    assert invalid_tool_input.is_error is True
                    invalid_quantity = await client_a.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 0}
                    )
                    assert invalid_quantity.is_error is True

                    added = (await client_a.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 2}
                    )).structured_content
                    assert added["success"] is True and added["total"] == 171.0

                    set_one = (await client_a.call_tool(
                        "update_cart_item", {"dish_id": "D0001", "quantity": 1}
                    )).structured_content
                    assert set_one["success"] is True and set_one["items"][0]["quantity"] == 1
                    set_three = (await client_a.call_tool(
                        "update_cart_item", {"dish_id": "D0001", "quantity": 3}
                    )).structured_content
                    assert set_three["success"] is True and set_three["items"][0]["quantity"] == 3
                    removed = (await client_a.call_tool(
                        "remove_from_cart", {"dish_id": "D0001"}
                    )).structured_content
                    assert removed["success"] is True and removed["items"] == []
                    missing = (await client_a.call_tool(
                        "remove_from_cart", {"dish_id": "D0001"}
                    )).structured_content
                    assert missing["success"] is False and missing["error"] == "Cart item not found"
                    added = (await client_a.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 2}
                    )).structured_content
                    assert added["success"] is True and added["total"] == 171.0

                    cart = (await client_a.call_tool("view_cart", {})).structured_content
                    assert cart["items"][0]["quantity"] == 2
                    assert cart["total"] == 171.0

                    preview = (await client_a.call_tool("preview_order", {})).structured_content
                    assert preview["success"] is True
                    assert preview["total"] == 171.0

                    placed = (await client_a.call_tool(
                        "place_order", {"confirmation_id": preview["confirmation_id"]}
                    )).structured_content
                    assert placed["success"] is True
                    assert placed["status"] == "PLACED"
                    assert placed["eta_available"] is True

                    tracked = (await client_a.call_tool(
                        "track_order", {"order_id": placed["id"]}
                    )).structured_content
                    assert tracked["success"] is True
                    assert tracked["status"] == "PLACED"
                    assert tracked["items"][0]["dish_id"] == "D0001"

                    cancelled = (await client_a.call_tool(
                        "cancel_order", {"order_id": placed["id"]}
                    )).structured_content
                    assert cancelled["success"] is True
                    assert cancelled["status"] == "CANCELLED"

                    http_b, client_b = await connect(token_b)
                    async with http_b:
                        async with client_b:
                            isolated_cart = (await client_b.call_tool("view_cart", {})).structured_content
                            assert isolated_cart["items"] == []
                            isolated_order = (await client_b.call_tool(
                                "track_order", {"order_id": placed["id"]}
                            )).structured_content
                            assert isolated_order["success"] is False
                            assert isolated_order["error_status"] == 404

            # Invalid input is a protocol-level tool error, not a server-side direct call.
            # Verify that the MCP client and endpoint completed the workflow over HTTP above.

