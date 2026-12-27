from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import (
    Base,
    Cart,
    CartItem,
    Diet,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.db.session import get_db
from app.main import app
from app.api.routes.eval import DEMO_DELIVERY_COORDINATES
from app.services.eta import calculate_order_eta
from app.api.routes.orders import record_conversational_order_approval


@pytest.fixture
def order_client(monkeypatch: pytest.MonkeyPatch, isolated_database):
    _, session_factory = isolated_database
    monkeypatch.setattr(settings, "jwt_secret_key", "order-test-secret-long-enough-for-hmac-123456")
    monkeypatch.setattr(settings, "order_confirmation_expire_minutes", 10)

    with session_factory() as session:
        user_a = User(diet=Diet.VEG, allergens=[], city="Pune", address="10 Sample Street")
        user_b = User(diet=Diet.VEG, allergens=[], city="Mumbai", address="20 Other Street")
        restaurant = Restaurant(
            id="R001",
            name="Test Restaurant",
            city="Pune",
            cuisine="Indian",
            description="Test restaurant",
            latitude=Decimal("18.520000"),
            longitude=Decimal("73.850000"),
            rating=Decimal("4.5"),
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        )
        session.add_all([user_a, user_b, restaurant])
        session.flush()
        session.add_all(
            [
                Dish(
                    id="D0001",
                    restaurant_id="R001",
                    name="Test Dosa",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=2,
                    allergens=["gluten"],
                    price=Decimal("10.25"),
                    prep_minutes=10,
                    rating=Decimal("4.2"),
                ),
                Dish(
                    id="D0002",
                    restaurant_id="R001",
                    name="Test Upma",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=0,
                    allergens=[],
                    price=Decimal("3.40"),
                    prep_minutes=12,
                    rating=Decimal("4.1"),
                ),
            ]
        )
        session.commit()
        user_a_id = user_a.id
        user_b_id = user_b.id

    def override_get_db():
        session: Session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session_factory, create_access_token(user_a_id), create_access_token(user_b_id)
    app.dependency_overrides.clear()


@pytest.fixture
def isolated_database():
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield engine, factory
    engine.dispose()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _put_item(client: TestClient, token: str, dish_id: str = "D0001", quantity: int = 2) -> None:
    response = client.post(
        "/api/cart/items",
        headers=_auth(token),
        json={"dish_id": dish_id, "quantity": quantity},
    )
    assert response.status_code == 200


def _preview(client: TestClient, token: str) -> dict:
    response = client.post("/api/orders/preview", headers=_auth(token))
    assert response.status_code == 200
    return response.json()


def _approve(session_factory, confirmation_id: str) -> None:
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation).where(OrderConfirmation.confirmation_id == uuid.UUID(confirmation_id)))
        assert confirmation is not None
        user = session.get(User, confirmation.user_id)
        assert user is not None
        assert record_conversational_order_approval(session, user, uuid.UUID(confirmation_id)) is True


def test_preview_rejects_empty_cart(order_client) -> None:
    client, session_factory, token_a, _ = order_client

    response = client.post("/api/orders/preview", headers=_auth(token_a))

    assert response.status_code == 400
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(OrderConfirmation)) == 0


def test_preview_saves_cart_snapshot_and_returns_confirmation(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, "D0001", 2)
    _put_item(client, token_a, "D0002", 3)

    response = _preview(client, token_a)

    assert response["confirmation_id"]
    assert response["expires_at"]
    assert response["delivery_address"] == "10 Sample Street"
    assert [item["dish_id"] for item in response["items"]] == ["D0001", "D0002"]
    assert response["subtotal"] == 30.7
    assert response["total"] == 30.7
    assert response["eta_minutes"] is None
    assert response["eta_available"] is False
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None
        assert session.get(User, confirmation.user_id) is not None
        assert confirmation.preview_snapshot is not None
        assert confirmation.preview_snapshot["items"][0]["unit_price"] == "10.25"
        assert confirmation.consumed_at is None
        assert session.scalar(select(func.count()).select_from(Order)) == 0
        assert session.scalar(select(func.count()).select_from(CartItem)) == 2


def test_website_approval_records_explicit_approval_and_allows_order(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)

    approved = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_a))
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})

    assert approved.status_code == 204
    assert placed.status_code == 201
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.conversational_approved_at is not None


def test_website_approval_rejects_foreign_expired_and_used_confirmations(order_client) -> None:
    client, session_factory, token_a, token_b = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)

    foreign = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_b))
    assert foreign.status_code == 404

    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()
    expired = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_a))
    assert expired.status_code == 410

    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None
        confirmation.expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        confirmation.consumed_at = datetime.now(timezone.utc)
        session.commit()
    used = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_a))
    assert used.status_code == 409


def test_website_approval_rejects_changed_cart(order_client) -> None:
    client, _, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    _put_item(client, token_a, "D0002", 1)

    response = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_a))

    assert response.status_code == 409
    assert "Cart changed" in response.json()["detail"]


def test_order_preview_without_delivery_coordinates_is_unavailable_and_non_mutating(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, quantity=2)

    preview = _preview(client, token_a)
    assert preview["eta_minutes"] is None
    assert preview["eta_available"] is False
    assert client.get("/api/cart", headers=_auth(token_a)).json()["items"][0]["quantity"] == 2
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.consumed_at is None
        assert session.scalar(select(func.count()).select_from(Order)) == 0
        assert session.scalar(select(func.count()).select_from(CartItem)) == 1


def test_neighbourhood_reference_is_used_for_preview_and_placement_without_persisting(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        assert user is not None
        user.address = "Flat 4, Baner, Pune"
        session.commit()
    _put_item(client, token_a, quantity=1)

    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    placed = client.post(
        "/api/orders",
        headers=_auth(token_a),
        json={"confirmation_id": preview["confirmation_id"]},
    )

    assert preview["eta_available"] is True
    assert placed.status_code == 201
    assert placed.json()["eta_minutes"] == preview["eta_minutes"]
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        order = session.scalar(select(Order))
        assert user is not None
        assert user.delivery_latitude is None
        assert user.delivery_longitude is None
        assert order is not None and order.eta_minutes == preview["eta_minutes"]


def test_unknown_city_without_coordinates_keeps_preview_eta_unavailable(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        assert user is not None
        user.city = "Jaipur"
        user.address = "Near Baner"
        session.commit()
    _put_item(client, token_a, quantity=1)

    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])

    assert preview["eta_minutes"] is None
    assert preview["eta_available"] is False


def test_evaluator_city_centre_coordinates_remain_the_eta_reference(order_client) -> None:
    client, session_factory, _, _ = order_client
    evaluator_response = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 500},
    )
    assert evaluator_response.status_code == 200
    evaluator_token = evaluator_response.json()["token"]
    _put_item(client, evaluator_token, quantity=1)

    preview = _preview(client, evaluator_token)

    coordinates = DEMO_DELIVERY_COORDINATES["pune"]
    with session_factory() as session:
        restaurant = session.get(Restaurant, "R001")
        assert restaurant is not None
        expected_eta = calculate_order_eta(*coordinates, [(restaurant, 10)])
    assert preview["eta_minutes"] == expected_eta


def test_order_placement_creates_order_snapshots_and_clears_cart(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, "D0001", 2)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])

    placed = client.post(
        "/api/orders",
        headers=_auth(token_a),
        json={"confirmation_id": preview["confirmation_id"]},
    )

    assert placed.status_code == 201
    body = placed.json()
    assert body["total_amount"] == 20.5
    assert body["items"][0]["dish_name"] == "Test Dosa"
    assert body["items"][0]["unit_price"] == 10.25
    assert body["eta_minutes"] is None
    assert body["eta_available"] is False
    assert client.get("/api/cart", headers=_auth(token_a)).json()["items"] == []
    with session_factory() as session:
        order = session.scalar(select(Order))
        confirmation = session.scalar(select(OrderConfirmation))
        item = session.scalar(select(OrderItem))
        assert order is not None
        assert confirmation is not None and confirmation.consumed_at is not None
        assert item is not None
        assert item.unit_price == Decimal("10.25")
        assert session.scalar(select(func.count()).select_from(CartItem)) == 0


def test_order_placement_calculates_single_restaurant_eta(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        assert user is not None
        user.address = "Near Baner"
        user.delivery_latitude = Decimal("18.520000")
        user.delivery_longitude = Decimal("73.850000")
        session.commit()
    _put_item(client, token_a, "D0001", 1)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    assert preview["eta_minutes"] == 15
    assert preview["eta_available"] is True
    response = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    assert response.status_code == 201
    assert response.json()["eta_minutes"] == 15
    assert response.json()["eta_available"] is True
    with session_factory() as session:
        order = session.scalar(select(Order))
        assert order is not None and order.eta_minutes == 15


def test_multi_restaurant_order_eta_is_maximum_group_eta(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        assert user is not None
        user.delivery_latitude = Decimal("18.520400")
        user.delivery_longitude = Decimal("73.856700")
        session.add(Restaurant(
            id="R002", name="Far Restaurant", city="Mumbai", cuisine="Indian", description="Test",
            latitude=Decimal("19.076000"), longitude=Decimal("72.877700"), rating=Decimal("4.0"),
            open_hours="all day", is_open=True, price_band=2,
        ))
        session.flush()
        session.add(Dish(
            id="D0003", restaurant_id="R002", name="Far Dish", veg_type="veg", jain_friendly=True,
            spice_level=2, allergens=[], price=Decimal("5.00"), prep_minutes=20, rating=Decimal("4.0"),
        ))
        session.commit()
    _put_item(client, token_a, "D0001", 1)
    _put_item(client, token_a, "D0003", 1)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    assert preview["eta_available"] is True
    assert preview["eta_minutes"] > 20
    response = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    assert response.status_code == 201
    # Mumbai distance dominates, with its 20 minute prep estimate.
    assert response.json()["eta_minutes"] > 20
    assert preview["eta_minutes"] == response.json()["eta_minutes"]


def test_order_history_detail_tracking_cancel_and_advance_are_owner_scoped(order_client) -> None:
    client, session_factory, token_a, token_b = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    order_id = placed.json()["id"]

    assert len(client.get("/api/orders", headers=_auth(token_a)).json()) == 1
    assert client.get(f"/api/orders/{order_id}", headers=_auth(token_a)).status_code == 200
    assert client.get(f"/api/orders/{order_id}/track", headers=_auth(token_a)).json()["status"] == "PLACED"
    assert client.get("/api/orders", headers=_auth(token_b)).json() == []
    assert client.get(f"/api/orders/{order_id}", headers=_auth(token_b)).status_code == 404
    assert client.get(f"/api/orders/{order_id}/track", headers=_auth(token_b)).status_code == 404
    assert client.post(f"/api/orders/{order_id}/advance", headers=_auth(token_b)).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth(token_a)).json()["status"] == "CANCELLED"
    assert client.post(f"/api/orders/{order_id}/advance", headers=_auth(token_a)).status_code == 409


def test_status_progression_and_cancellation_cutoff(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    order_id = placed.json()["id"]

    statuses = []
    for _ in range(3):
        response = client.post(f"/api/orders/{order_id}/advance", headers=_auth(token_a))
        assert response.status_code == 200
        statuses.append(response.json()["status"])
    assert statuses == ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"]
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth(token_a)).status_code == 409
    delivered = client.post(f"/api/orders/{order_id}/advance", headers=_auth(token_a))
    assert delivered.json()["status"] == "DELIVERED"
    assert client.post(f"/api/orders/{order_id}/advance", headers=_auth(token_a)).status_code == 409
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth(token_a)).status_code == 409


def test_order_lifecycle_endpoints_require_authentication(order_client) -> None:
    client, _, _, _ = order_client
    order_id = uuid.uuid4()
    assert client.get("/api/orders").status_code == 401
    assert client.get(f"/api/orders/{order_id}").status_code == 401
    assert client.get(f"/api/orders/{order_id}/track").status_code == 401
    assert client.post(f"/api/orders/{order_id}/advance").status_code == 401
    assert client.post(f"/api/orders/{order_id}/cancel").status_code == 401


def test_order_item_price_is_a_historical_snapshot(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, quantity=1)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    response = client.post(
        "/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]}
    )
    assert response.status_code == 201

    with session_factory() as session:
        dish = session.get(Dish, "D0001")
        order_item = session.scalar(select(OrderItem))
        assert dish is not None and order_item is not None
        dish.price = Decimal("88.00")
        session.commit()
    with session_factory() as session:
        order_item = session.scalar(select(OrderItem))
        assert order_item is not None
        assert order_item.unit_price == Decimal("10.25")


def test_placement_requires_valid_confirmation(order_client) -> None:
    client, _, token_a, _ = order_client

    missing = client.post("/api/orders", headers=_auth(token_a), json={})
    malformed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": "bad"})
    unknown = client.post(
        "/api/orders", headers=_auth(token_a), json={"confirmation_id": str(uuid.uuid4())}
    )

    assert missing.status_code == 422
    assert malformed.status_code == 422
    assert unknown.status_code == 404


def test_backend_rejects_direct_placement_without_recorded_conversational_approval(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)

    response = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})

    assert response.status_code == 409
    assert "explicit confirmation" in response.json()["detail"].lower()
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 0


def test_new_preview_invalidates_previous_confirmation_and_approval(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    first = _preview(client, token_a)
    _approve(session_factory, first["confirmation_id"])
    second = _preview(client, token_a)

    old_attempt = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": first["confirmation_id"]})
    assert old_attempt.status_code == 409
    assert "already used" in old_attempt.json()["detail"].lower()
    _approve(session_factory, second["confirmation_id"])
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": second["confirmation_id"]})
    assert placed.status_code == 201


def test_expired_confirmation_is_rejected(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()

    response = client.post(
        "/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]}
    )

    assert response.status_code == 410
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.conversational_approved_at is None


def test_confirmation_cannot_be_used_by_another_user(order_client) -> None:
    client, session_factory, token_a, token_b = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)

    response = client.post(
        "/api/orders", headers=_auth(token_b), json={"confirmation_id": preview["confirmation_id"]}
    )

    assert response.status_code == 404
    with session_factory() as session:
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.consumed_at is None
        assert session.scalar(select(func.count()).select_from(Order)) == 0


def test_consumed_confirmation_cannot_be_reused(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    payload = {"confirmation_id": preview["confirmation_id"]}
    _approve(session_factory, preview["confirmation_id"])

    first = client.post("/api/orders", headers=_auth(token_a), json=payload)
    second = client.post("/api/orders", headers=_auth(token_a), json=payload)

    assert first.status_code == 201
    assert second.status_code == 409
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 1


@pytest.mark.parametrize("change", ["quantity", "dish_price"])
def test_cart_or_price_change_after_preview_requires_new_preview(order_client, change: str) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    if change == "quantity":
        client.patch("/api/cart/items/D0001", headers=_auth(token_a), json={"quantity": 3})
    else:
        with session_factory() as session:
            dish = session.get(Dish, "D0001")
            assert dish is not None
            dish.price = Decimal("10.26")
            session.commit()

    response = client.post(
        "/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]}
    )

    assert response.status_code == 409
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 0
        confirmation = session.scalar(select(OrderConfirmation))
        assert confirmation is not None and confirmation.consumed_at is not None
        assert confirmation.conversational_approved_at is None


def test_duplicate_placement_attempt_cannot_create_two_orders(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a)
    preview = _preview(client, token_a)
    payload = {"confirmation_id": preview["confirmation_id"]}
    _approve(session_factory, preview["confirmation_id"])

    first = client.post("/api/orders", headers=_auth(token_a), json=payload)
    retry = client.post("/api/orders", headers=_auth(token_a), json=payload)

    assert first.status_code == 201
    assert retry.status_code == 409
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 1


def test_order_endpoints_require_authentication(order_client) -> None:
    client, _, _, _ = order_client

    preview = client.post("/api/orders/preview")
    placement = client.post("/api/orders", json={"confirmation_id": str(uuid.uuid4())})

    assert preview.status_code == 401
    assert placement.status_code == 401


@pytest.mark.parametrize("price,requires_extra", [(Decimal("1999.99"), False), (Decimal("2000.00"), False), (Decimal("2000.01"), True)])
def test_high_value_orders_require_separate_explicit_confirmation(order_client, price, requires_extra) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        dish = session.get(Dish, "D0001")
        dish.price = price
        session.commit()
    _put_item(client, token_a, quantity=1)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    attempt = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    if not requires_extra:
        assert attempt.status_code == 201
        return
    assert attempt.status_code == 409
    assert "₹2,000" in attempt.json()["detail"]
    approved = client.post(f"/api/orders/{preview['confirmation_id']}/confirm-high-value", headers=_auth(token_a))
    assert approved.status_code == 204
    _approve(session_factory, preview["confirmation_id"])
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    assert placed.status_code == 201
    assert placed.json()["total_amount"] == 2000.01


def test_website_approval_does_not_bypass_high_value_confirmation(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    with session_factory() as session:
        dish = session.get(Dish, "D0001")
        assert dish is not None
        dish.price = Decimal("2000.01")
        session.commit()
    _put_item(client, token_a, quantity=1)
    preview = _preview(client, token_a)

    approved = client.post(f"/api/orders/{preview['confirmation_id']}/approve", headers=_auth(token_a))
    blocked = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    high_value_approved = client.post(
        f"/api/orders/{preview['confirmation_id']}/confirm-high-value", headers=_auth(token_a)
    )
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})

    assert approved.status_code == 204
    assert blocked.status_code == 409
    assert "high-value" in blocked.json()["detail"]
    assert high_value_approved.status_code == 204
    assert placed.status_code == 201


def test_order_preview_revalidates_profile_after_cart_add(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, quantity=1)
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        user.allergens = ["gluten"]
        session.commit()
    preview = client.post("/api/orders/preview", headers=_auth(token_a))
    assert preview.status_code == 400
    assert "allergen" in preview.json()["detail"].lower()


def test_order_placement_revalidates_profile_after_preview(order_client) -> None:
    client, session_factory, token_a, _ = order_client
    _put_item(client, token_a, quantity=1)
    preview = _preview(client, token_a)
    _approve(session_factory, preview["confirmation_id"])
    with session_factory() as session:
        user = session.scalar(select(User).where(User.city == "Pune"))
        user.allergens = ["gluten"]
        session.commit()
    placed = client.post("/api/orders", headers=_auth(token_a), json={"confirmation_id": preview["confirmation_id"]})
    assert placed.status_code == 400
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 0
