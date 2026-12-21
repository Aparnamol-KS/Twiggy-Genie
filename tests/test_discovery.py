from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Dish, Restaurant
from app.db.session import get_db
from app.main import app


@pytest.fixture
def discovery_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with session_factory() as session:
        session.add_all(
            [
                Restaurant(
                    id="R001",
                    name="Chaat Hub",
                    city="Pune",
                    cuisine="Indian",
                    description="Local chaat",
                    latitude=Decimal("18.520000"),
                    longitude=Decimal("73.850000"),
                    rating=Decimal("4.5"),
                    open_hours="10:00-22:00",
                    is_open=True,
                    price_band=2,
                ),
                Restaurant(
                    id="R002",
                    name="Dosa House",
                    city="Bengaluru",
                    cuisine="South Indian",
                    description="Dosa and more",
                    latitude=Decimal("13.042210"),
                    longitude=Decimal("77.613550"),
                    rating=Decimal("3.8"),
                    open_hours="09:00-21:00",
                    is_open=False,
                    price_band=3,
                ),
            ]
        )
        session.add_all(
            [
                Dish(
                    id="D0001",
                    restaurant_id="R001",
                    name="Mysore Masala Dosa",
                    veg_type="veg",
                    jain_friendly=False,
                    spice_level=4,
                    allergens=["gluten"],
                    price=Decimal("343.00"),
                    prep_minutes=10,
                    rating=Decimal("4.1"),
                ),
                Dish(
                    id="D0002",
                    restaurant_id="R001",
                    name="Rava Upma",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=0,
                    allergens=[],
                    price=Decimal("120.00"),
                    prep_minutes=15,
                    rating=Decimal("4.6"),
                ),
                Dish(
                    id="D0003",
                    restaurant_id="R002",
                    name="Plain Dosa",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=1,
                    allergens=[],
                    price=Decimal("90.00"),
                    prep_minutes=12,
                    rating=Decimal("3.9"),
                ),
            ]
        )
        session.commit()

    def override_get_db():
        session: Session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def test_list_restaurants_returns_safe_useful_fields(discovery_client: TestClient) -> None:
    response = discovery_client.get("/api/restaurants")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["R001", "R002"]
    assert response.json()[0]["cuisine"] == "Indian"
    assert response.json()[0]["is_open"] is True
    assert "dishes" not in response.json()[0]


def test_combined_restaurant_filters(discovery_client: TestClient) -> None:
    response = discovery_client.get(
        "/api/restaurants",
        params={
            "name": "chaat",
            "city": "Pune",
            "cuisine": "Indian",
            "is_open": "true",
            "price_band": 2,
            "min_rating": 4.2,
        },
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["R001"]


def test_restaurant_search_handles_empty_results_and_pagination(discovery_client: TestClient) -> None:
    empty = discovery_client.get("/api/restaurants", params={"city": "Delhi"})
    page = discovery_client.get("/api/restaurants", params={"limit": 1, "offset": 1})

    assert empty.status_code == 200
    assert empty.json() == []
    assert [item["id"] for item in page.json()] == ["R002"]


@pytest.mark.parametrize(
    "params",
    [
        {"name": ""},
        {"is_open": "sometimes"},
        {"price_band": 5},
        {"min_rating": 5.1},
        {"limit": 0},
        {"offset": -1},
    ],
)
def test_invalid_restaurant_filters_return_422(discovery_client: TestClient, params: dict) -> None:
    response = discovery_client.get("/api/restaurants", params=params)

    assert response.status_code == 422


def test_restaurant_menu_returns_dishes_and_dietary_details(discovery_client: TestClient) -> None:
    response = discovery_client.get("/api/restaurants/R001/menu")

    assert response.status_code == 200
    assert response.json()["restaurant"]["id"] == "R001"
    assert response.json()["restaurant"]["cuisine"] == "Indian"
    assert [item["id"] for item in response.json()["dishes"]] == ["D0001", "D0002"]
    assert response.json()["dishes"][0]["allergens"] == ["gluten"]
    assert response.json()["dishes"][0]["veg_type"] == "veg"
    assert response.json()["dishes"][1]["spice_level"] == 0
    assert response.json()["dishes"][0]["price"] == 343


def test_menu_reports_missing_or_malformed_restaurant_ids(discovery_client: TestClient) -> None:
    missing = discovery_client.get("/api/restaurants/R003/menu")
    malformed = discovery_client.get("/api/restaurants/nope/menu")

    assert missing.status_code == 404
    assert malformed.status_code == 422


def test_individual_dish_retrieval_and_missing_ids(discovery_client: TestClient) -> None:
    found = discovery_client.get("/api/dishes/D0001")
    missing = discovery_client.get("/api/dishes/D9999")
    malformed = discovery_client.get("/api/dishes/nope")

    assert found.status_code == 200
    assert found.json()["restaurant_id"] == "R001"
    assert found.json()["name"] == "Mysore Masala Dosa"
    assert missing.status_code == 404
    assert malformed.status_code == 422
