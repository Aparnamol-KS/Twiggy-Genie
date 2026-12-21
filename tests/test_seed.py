import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.dataset_validation import EXPECTED_DISHES, EXPECTED_RESTAURANTS
from app.db.models import Base, Dish, Restaurant
from app.db.seed import DatasetValidationError, seed_from_directory


def _restaurant_record(number: int) -> dict:
    return {
        "id": f"R{number:03d}",
        "name": f"Restaurant {number}",
        "city": "Pune",
        "cuisine": "Indian",
        "description": "Test restaurant",
        "lat": 18.52,
        "lng": 73.85,
        "rating": 4.5,
        "open_hours": "10:00-22:00",
        "is_open": True,
        "price_band": 2,
    }


def _dish_record(number: int) -> dict:
    restaurant_number = (number - 1) % EXPECTED_RESTAURANTS + 1
    return {
        "id": f"D{number:04d}",
        "restaurant_id": f"R{restaurant_number:03d}",
        "name": f"Dish {number}",
        "veg_type": "veg",
        "jain_friendly": True,
        "spice_level": 0 if number == 1 else 3,
        "allergens": [],
        "price": 100,
        "prep_minutes": 15,
        "rating": 4.2,
    }


@pytest.fixture(scope="module")
def source_directory(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("seed-source")
    restaurants = [_restaurant_record(number) for number in range(1, EXPECTED_RESTAURANTS + 1)]
    dishes = [_dish_record(number) for number in range(1, EXPECTED_DISHES + 1)]
    (directory / "restaurants.json").write_text(json.dumps(restaurants), encoding="utf-8")
    (directory / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")
    return directory


@pytest.fixture
def isolated_database() -> tuple[object, sessionmaker[Session]]:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield engine, factory
    engine.dispose()


def _copy_source(source_directory: Path, destination: Path) -> Path:
    target = destination / "data"
    shutil.copytree(source_directory, target)
    return target


def _read_json(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, records: list[dict]) -> None:
    path.write_text(json.dumps(records), encoding="utf-8")


def test_seeds_new_restaurants_and_dishes(source_directory: Path, tmp_path: Path, isolated_database) -> None:
    data_directory = _copy_source(source_directory, tmp_path)
    _, factory = isolated_database

    result = seed_from_directory(data_directory, factory)

    assert (result.restaurants.inserted, result.restaurants.updated, result.restaurants.unchanged) == (120, 0, 0)
    assert (result.dishes.inserted, result.dishes.updated, result.dishes.unchanged) == (3000, 0, 0)
    assert result.restaurants.total_after == 120
    assert result.dishes.total_after == 3000
    with factory() as session:
        assert session.get(Dish, "D0001").spice_level == 0
        assert session.get(Dish, "D0001").restaurant_id == "R001"


def test_updates_only_source_fields_that_changed(source_directory: Path, tmp_path: Path, isolated_database) -> None:
    data_directory = _copy_source(source_directory, tmp_path)
    _, factory = isolated_database
    seed_from_directory(data_directory, factory)

    restaurants = _read_json(data_directory / "restaurants.json")
    dishes = _read_json(data_directory / "dishes.json")
    restaurants[0]["name"] = "Renamed Restaurant"
    dishes[0]["price"] = 125
    _write_json(data_directory / "restaurants.json", restaurants)
    _write_json(data_directory / "dishes.json", dishes)

    result = seed_from_directory(data_directory, factory)

    assert (result.restaurants.inserted, result.restaurants.updated, result.restaurants.unchanged) == (0, 1, 119)
    assert (result.dishes.inserted, result.dishes.updated, result.dishes.unchanged) == (0, 1, 2999)
    with factory() as session:
        assert session.get(Restaurant, "R001").name == "Renamed Restaurant"
        assert session.get(Dish, "D0001").price == 125


def test_unchanged_records_are_not_updated_and_repeated_runs_are_idempotent(
    source_directory: Path, tmp_path: Path, isolated_database
) -> None:
    data_directory = _copy_source(source_directory, tmp_path)
    engine, factory = isolated_database
    seed_from_directory(data_directory, factory)
    updates: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def record_updates(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE"):
            updates.append(statement)

    first_repeat = seed_from_directory(data_directory, factory)
    second_repeat = seed_from_directory(data_directory, factory)

    for result in (first_repeat, second_repeat):
        assert (result.restaurants.inserted, result.restaurants.updated, result.restaurants.unchanged) == (0, 0, 120)
        assert (result.dishes.inserted, result.dishes.updated, result.dishes.unchanged) == (0, 0, 3000)
    assert updates == []


def test_failure_while_inserting_dishes_rolls_back_restaurants(
    source_directory: Path, tmp_path: Path, isolated_database
) -> None:
    data_directory = _copy_source(source_directory, tmp_path)
    engine, factory = isolated_database
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TRIGGER fail_dish_insert BEFORE INSERT ON dishes "
            "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
        )

    with pytest.raises(IntegrityError):
        seed_from_directory(data_directory, factory)

    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Restaurant)) == 0
        assert session.scalar(select(func.count()).select_from(Dish)) == 0


def test_invalid_datasets_prevent_database_session_creation(
    source_directory: Path, tmp_path: Path
) -> None:
    data_directory = _copy_source(source_directory, tmp_path)
    dishes = _read_json(data_directory / "dishes.json")
    dishes[0]["price"] = -1
    _write_json(data_directory / "dishes.json", dishes)
    session_factory_called = False

    def session_factory():
        nonlocal session_factory_called
        session_factory_called = True
        raise AssertionError("database session should not be created for invalid data")

    with pytest.raises(DatasetValidationError) as error:
        seed_from_directory(data_directory, session_factory)

    assert not session_factory_called
    assert any(issue.record_id == "D0001" and issue.field == "price" for issue in error.value.report.issues)
