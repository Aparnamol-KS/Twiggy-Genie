"""Validate and idempotently seed restaurants and dishes from JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.dataset_validation import ValidationReport, validate_dataset_files
from app.db.models import Dish, Restaurant
from app.db.session import SessionLocal


@dataclass
class TableSeedStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    total_after: int = 0


@dataclass
class SeedResult:
    restaurants: TableSeedStats
    dishes: TableSeedStats


class DatasetValidationError(ValueError):
    def __init__(self, report: ValidationReport):
        self.report = report
        super().__init__(f"Dataset validation failed with {len(report.issues)} error(s)")


def _restaurant_values(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": record["name"],
        "city": record["city"],
        "cuisine": record["cuisine"],
        "description": record["description"],
        "latitude": Decimal(str(record["lat"])),
        "longitude": Decimal(str(record["lng"])),
        "rating": Decimal(str(record["rating"])),
        "open_hours": record["open_hours"],
        "is_open": record["is_open"],
        "price_band": record["price_band"],
    }


def _dish_values(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "restaurant_id": record["restaurant_id"],
        "name": record["name"],
        "veg_type": record["veg_type"],
        "jain_friendly": record["jain_friendly"],
        "spice_level": record["spice_level"],
        "allergens": record["allergens"],
        "price": Decimal(str(record["price"])),
        "prep_minutes": record["prep_minutes"],
        "rating": Decimal(str(record["rating"])),
    }


def _upsert_records(
    session: Session,
    model: type[Restaurant] | type[Dish],
    records: list[dict[str, Any]],
    value_converter: Callable[[dict[str, Any]], dict[str, Any]],
) -> TableSeedStats:
    stats = TableSeedStats()
    for record in records:
        record_id = record["id"]
        values = value_converter(record)
        existing = session.get(model, record_id)

        if existing is None:
            session.add(model(id=record_id, **values))
            stats.inserted += 1
            continue

        changed = False
        for field, source_value in values.items():
            if getattr(existing, field) != source_value:
                setattr(existing, field, source_value)
                changed = True

        if changed:
            stats.updated += 1
        else:
            stats.unchanged += 1

    return stats


def _read_json_records(data_directory: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with (data_directory / "restaurants.json").open(encoding="utf-8") as file:
        restaurants = json.load(file)
    with (data_directory / "dishes.json").open(encoding="utf-8") as file:
        dishes = json.load(file)
    return restaurants, dishes


def seed_from_directory(
    data_directory: Path,
    session_factory: Callable[[], Session] = SessionLocal,
) -> SeedResult:
    """Validate the JSON files, then seed both tables in one transaction."""
    report = validate_dataset_files(data_directory)
    if not report.is_valid:
        raise DatasetValidationError(report)

    restaurants, dishes = _read_json_records(data_directory)
    session = session_factory()
    try:
        with session.begin():
            restaurant_stats = _upsert_records(
                session, Restaurant, restaurants, _restaurant_values
            )
            session.flush()

            dish_stats = _upsert_records(session, Dish, dishes, _dish_values)
            session.flush()

            restaurant_stats.total_after = session.scalar(
                select(func.count()).select_from(Restaurant)
            ) or 0
            dish_stats.total_after = session.scalar(select(func.count()).select_from(Dish)) or 0
    finally:
        session.close()

    return SeedResult(restaurant_stats, dish_stats)


def main() -> int:
    project_root = Path(__file__).resolve().parents[2]
    data_directory = project_root / "data"
    try:
        result = seed_from_directory(data_directory)
    except DatasetValidationError as error:
        print(str(error))
        for issue in error.report.issues:
            print(f"ERROR {issue}")
        return 1
    except Exception as error:
        print(f"Seeding failed; the database transaction was rolled back: {error}")
        return 1

    print("Restaurant seed results:")
    print(f"  Inserted: {result.restaurants.inserted}")
    print(f"  Updated: {result.restaurants.updated}")
    print(f"  Unchanged: {result.restaurants.unchanged}")
    print(f"  Total after seeding: {result.restaurants.total_after}")
    print("Dish seed results:")
    print(f"  Inserted: {result.dishes.inserted}")
    print(f"  Updated: {result.dishes.updated}")
    print(f"  Unchanged: {result.dishes.unchanged}")
    print(f"  Total after seeding: {result.dishes.total_after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
