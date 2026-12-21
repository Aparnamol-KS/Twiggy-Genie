"""Validate the JSON source data before a future database seed operation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


EXPECTED_RESTAURANTS = 120
EXPECTED_DISHES = 3000
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}


@dataclass(frozen=True)
class ValidationIssue:
    dataset: str
    record_id: str
    field: str
    message: str

    def __str__(self) -> str:
        return f"{self.dataset}: record {self.record_id}, field {self.field}: {self.message}"


@dataclass
class ValidationReport:
    restaurant_count: int
    dish_count: int
    issues: list[ValidationIssue]

    @property
    def is_valid(self) -> bool:
        return not self.issues


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_string(
    record: dict[str, Any],
    field: str,
    max_length: int | None,
    dataset: str,
    record_id: str,
    issues: list[ValidationIssue],
) -> None:
    value = record.get(field)
    if not isinstance(value, str):
        issues.append(ValidationIssue(dataset, record_id, field, "must be a string"))
    elif max_length is not None and len(value) > max_length:
        issues.append(ValidationIssue(dataset, record_id, field, f"must be at most {max_length} characters"))


def _check_integer(
    record: dict[str, Any],
    field: str,
    dataset: str,
    record_id: str,
    issues: list[ValidationIssue],
) -> int | None:
    value = record.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        issues.append(ValidationIssue(dataset, record_id, field, "must be an integer"))
        return None
    return value


def _check_numeric(
    record: dict[str, Any],
    field: str,
    precision: int,
    scale: int,
    dataset: str,
    record_id: str,
    issues: list[ValidationIssue],
) -> Decimal | None:
    value = record.get(field)
    if not _is_number(value):
        issues.append(ValidationIssue(dataset, record_id, field, "must be a number"))
        return None

    try:
        number = Decimal(str(value))
    except InvalidOperation:
        issues.append(ValidationIssue(dataset, record_id, field, "must be a finite number"))
        return None
    if not number.is_finite():
        issues.append(ValidationIssue(dataset, record_id, field, "must be a finite number"))
        return None

    whole_digits = max(number.copy_abs().adjusted() + 1, 0) if number else 0
    decimal_places = max(-number.as_tuple().exponent, 0)
    if whole_digits > precision - scale or decimal_places > scale:
        issues.append(
            ValidationIssue(
                dataset,
                record_id,
                field,
                f"does not fit Numeric({precision}, {scale})",
            )
        )
    return number


def _check_range(
    value: Decimal | int | None,
    field: str,
    minimum: int,
    maximum: int,
    dataset: str,
    record_id: str,
    issues: list[ValidationIssue],
) -> None:
    if value is not None and not minimum <= value <= maximum:
        issues.append(
            ValidationIssue(dataset, record_id, field, f"must be between {minimum} and {maximum}")
        )


def _load_records(value: Any, dataset: str, issues: list[ValidationIssue]) -> list[Any]:
    if not isinstance(value, list):
        issues.append(ValidationIssue(dataset, "<file>", "$", "must contain a JSON array"))
        return []
    return value


def validate_datasets(
    restaurants_data: Any,
    dishes_data: Any,
    *,
    expected_restaurants: int = EXPECTED_RESTAURANTS,
    expected_dishes: int = EXPECTED_DISHES,
) -> ValidationReport:
    """Validate restaurant and dish JSON values against model and migration rules."""
    issues: list[ValidationIssue] = []
    restaurants = _load_records(restaurants_data, "restaurants.json", issues)
    dishes = _load_records(dishes_data, "dishes.json", issues)

    if len(restaurants) != expected_restaurants:
        issues.append(
            ValidationIssue(
                "restaurants.json",
                "<file>",
                "$",
                f"expected {expected_restaurants} records, found {len(restaurants)}",
            )
        )
    if len(dishes) != expected_dishes:
        issues.append(
            ValidationIssue(
                "dishes.json",
                "<file>",
                "$",
                f"expected {expected_dishes} records, found {len(dishes)}",
            )
        )

    restaurant_ids: set[str] = set()
    restaurant_fields = {
        "name": 200,
        "city": 100,
        "cuisine": 100,
        "description": None,
        "open_hours": 100,
    }
    for index, record in enumerate(restaurants, start=1):
        record_id = f"<record {index}>"
        if not isinstance(record, dict):
            issues.append(ValidationIssue("restaurants.json", record_id, "$", "must be an object"))
            continue

        value = record.get("id")
        if not isinstance(value, str):
            issues.append(ValidationIssue("restaurants.json", record_id, "id", "must be a string"))
        else:
            record_id = value
            if not re.fullmatch(r"R\d{3}", value):
                issues.append(ValidationIssue("restaurants.json", record_id, "id", "must match R followed by 3 digits"))
            if len(value) > 10:
                issues.append(ValidationIssue("restaurants.json", record_id, "id", "exceeds String(10)"))
            if value in restaurant_ids:
                issues.append(ValidationIssue("restaurants.json", record_id, "id", "duplicate restaurant ID"))
            restaurant_ids.add(value)

        for field, max_length in restaurant_fields.items():
            _check_string(record, field, max_length, "restaurants.json", record_id, issues)

        for field in ("lat", "lng"):
            _check_numeric(record, field, 9, 6, "restaurants.json", record_id, issues)

        rating = _check_numeric(record, "rating", 2, 1, "restaurants.json", record_id, issues)
        _check_range(rating, "rating", 0, 5, "restaurants.json", record_id, issues)

        price_band = _check_integer(record, "price_band", "restaurants.json", record_id, issues)
        _check_range(price_band, "price_band", 1, 4, "restaurants.json", record_id, issues)

        if not isinstance(record.get("is_open"), bool):
            issues.append(ValidationIssue("restaurants.json", record_id, "is_open", "must be a boolean"))

    dish_ids: set[str] = set()
    dish_string_fields = {"name": 200, "veg_type": 20}
    for index, record in enumerate(dishes, start=1):
        record_id = f"<record {index}>"
        if not isinstance(record, dict):
            issues.append(ValidationIssue("dishes.json", record_id, "$", "must be an object"))
            continue

        value = record.get("id")
        if not isinstance(value, str):
            issues.append(ValidationIssue("dishes.json", record_id, "id", "must be a string"))
        else:
            record_id = value
            if not re.fullmatch(r"D\d{4}", value):
                issues.append(ValidationIssue("dishes.json", record_id, "id", "must match D followed by 4 digits"))
            if len(value) > 10:
                issues.append(ValidationIssue("dishes.json", record_id, "id", "exceeds String(10)"))
            if value in dish_ids:
                issues.append(ValidationIssue("dishes.json", record_id, "id", "duplicate dish ID"))
            dish_ids.add(value)

        for field, max_length in dish_string_fields.items():
            _check_string(record, field, max_length, "dishes.json", record_id, issues)

        restaurant_id = record.get("restaurant_id")
        if not isinstance(restaurant_id, str):
            issues.append(ValidationIssue("dishes.json", record_id, "restaurant_id", "must be a string"))
        elif restaurant_id not in restaurant_ids:
            issues.append(
                ValidationIssue(
                    "dishes.json", record_id, "restaurant_id", f"references missing restaurant {restaurant_id}"
                )
            )

        veg_type = record.get("veg_type")
        if isinstance(veg_type, str) and veg_type not in VALID_VEG_TYPES:
            issues.append(
                ValidationIssue("dishes.json", record_id, "veg_type", "must be veg, egg, or nonveg")
            )

        if not isinstance(record.get("jain_friendly"), bool):
            issues.append(ValidationIssue("dishes.json", record_id, "jain_friendly", "must be a boolean"))

        spice_level = _check_integer(record, "spice_level", "dishes.json", record_id, issues)
        _check_range(spice_level, "spice_level", 0, 5, "dishes.json", record_id, issues)

        price = _check_numeric(record, "price", 10, 2, "dishes.json", record_id, issues)
        if price is not None and price < 0:
            issues.append(ValidationIssue("dishes.json", record_id, "price", "must be non-negative"))

        rating = _check_numeric(record, "rating", 2, 1, "dishes.json", record_id, issues)
        _check_range(rating, "rating", 0, 5, "dishes.json", record_id, issues)

        prep_minutes = _check_integer(record, "prep_minutes", "dishes.json", record_id, issues)
        if prep_minutes is not None and not -(2**31) <= prep_minutes < 2**31:
            issues.append(ValidationIssue("dishes.json", record_id, "prep_minutes", "does not fit a PostgreSQL Integer"))

        allergens = record.get("allergens")
        if not isinstance(allergens, list) or any(not isinstance(item, str) for item in allergens):
            issues.append(
                ValidationIssue("dishes.json", record_id, "allergens", "must be a JSON array of strings")
            )

    return ValidationReport(len(restaurants), len(dishes), issues)


def validate_dataset_files(data_directory: Path) -> ValidationReport:
    """Read the JSON source files and validate them without opening a database connection."""
    restaurant_path = data_directory / "restaurants.json"
    dish_path = data_directory / "dishes.json"
    issues: list[ValidationIssue] = []
    loaded: dict[str, Any] = {}
    for path in (restaurant_path, dish_path):
        try:
            with path.open(encoding="utf-8") as file:
                loaded[path.name] = json.load(file)
        except (OSError, json.JSONDecodeError) as error:
            issues.append(ValidationIssue(path.name, "<file>", "$", str(error)))

    if issues:
        return ValidationReport(
            len(loaded.get("restaurants.json", [])) if isinstance(loaded.get("restaurants.json"), list) else 0,
            len(loaded.get("dishes.json", [])) if isinstance(loaded.get("dishes.json"), list) else 0,
            issues,
        )

    restaurants = loaded["restaurants.json"]
    dishes = loaded["dishes.json"]
    return validate_datasets(restaurants, dishes)


def main() -> int:
    project_root = Path(__file__).resolve().parents[2]
    report = validate_dataset_files(project_root / "data")
    print(f"Restaurants: {report.restaurant_count} (expected {EXPECTED_RESTAURANTS})")
    print(f"Dishes: {report.dish_count} (expected {EXPECTED_DISHES})")
    if report.issues:
        for issue in report.issues:
            print(f"ERROR {issue}")
        print(f"Validation failed with {len(report.issues)} error(s).")
        return 1

    print("Dataset validation passed with no errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
