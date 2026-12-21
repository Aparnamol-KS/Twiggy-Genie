from pathlib import Path

from app.db.dataset_validation import validate_dataset_files, validate_datasets


def test_repository_json_datasets_are_valid() -> None:
    data_directory = Path(__file__).resolve().parents[1] / "data"

    report = validate_dataset_files(data_directory)

    assert report.restaurant_count == 120
    assert report.dish_count == 3000
    assert report.issues == []


def test_invalid_records_report_ids_and_fields() -> None:
    restaurants = [
        {
            "id": "R001",
            "name": "Place One",
            "city": "Pune",
            "cuisine": "Indian",
            "description": "One",
            "lat": 18.5,
            "lng": 73.8,
            "rating": 5.5,
            "open_hours": "10:00-22:00",
            "is_open": "yes",
            "price_band": 5,
        },
        {
            "id": "R001",
            "name": "Place Two",
            "city": "Pune",
            "cuisine": "Indian",
            "description": "Two",
            "lat": 18.5,
            "lng": 73.8,
            "rating": 4.0,
            "open_hours": "10:00-22:00",
            "is_open": True,
            "price_band": 2,
        },
    ]
    dishes = [
        {
            "id": "D0001",
            "restaurant_id": "R999",
            "name": "Dish One",
            "veg_type": "plant",
            "jain_friendly": 1,
            "spice_level": 6,
            "allergens": "peanut",
            "price": -3,
            "prep_minutes": 10,
            "rating": 4.0,
        },
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Dish Two",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 0,
            "allergens": [],
            "price": 10,
            "prep_minutes": 10,
            "rating": 4.0,
        },
    ]

    report = validate_datasets(
        restaurants,
        dishes,
        expected_restaurants=2,
        expected_dishes=2,
    )
    found = {(issue.record_id, issue.field) for issue in report.issues}

    assert {("R001", "id"), ("R001", "rating"), ("R001", "is_open"), ("R001", "price_band")} <= found
    assert {
        ("D0001", "id"),
        ("D0001", "restaurant_id"),
        ("D0001", "veg_type"),
        ("D0001", "jain_friendly"),
        ("D0001", "spice_level"),
        ("D0001", "allergens"),
        ("D0001", "price"),
    } <= found
