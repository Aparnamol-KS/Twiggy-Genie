from decimal import Decimal

import pytest

from app.db.models import Restaurant
from app.services.eta import (
    calculate_group_etas,
    calculate_order_eta,
    haversine_distance_km,
    select_eta_reference_coordinates,
)


def restaurant(restaurant_id: str, latitude: str, longitude: str) -> Restaurant:
    return Restaurant(
        id=restaurant_id,
        name=restaurant_id,
        city="Pune",
        cuisine="Indian",
        description="Test",
        latitude=Decimal(latitude),
        longitude=Decimal(longitude),
        rating=Decimal("4.0"),
        open_hours="all day",
        is_open=True,
        price_band=1,
    )


def test_haversine_distance_is_zero_for_same_point_and_reasonable_for_city_distance() -> None:
    assert haversine_distance_km(12.0, 77.0, 12.0, 77.0) == 0
    assert haversine_distance_km(12.9716, 77.5946, 19.0760, 72.8777) == pytest.approx(841, rel=0.02)


def test_single_restaurant_eta_uses_maximum_prep_and_five_minute_floor() -> None:
    r = restaurant("R001", "18.520000", "73.850000")
    groups = calculate_group_etas(18.5204, 73.8567, [(r, 10), (r, 14)])
    assert groups == {"R001": 19}
    assert calculate_order_eta(18.5204, 73.8567, [(r, 14)]) == 19


def test_multi_restaurant_eta_is_the_largest_group_eta() -> None:
    near = restaurant("R001", "18.520000", "73.850000")
    far = restaurant("R002", "19.076000", "72.877700")
    groups = calculate_group_etas(18.5204, 73.8567, [(near, 10), (far, 20)])
    assert groups is not None and groups["R001"] < groups["R002"]
    assert calculate_order_eta(18.5204, 73.8567, [(near, 10), (far, 20)]) == max(groups.values())


def test_missing_customer_coordinates_make_eta_unavailable() -> None:
    r = restaurant("R001", "18.520000", "73.850000")
    assert calculate_group_etas(None, None, [(r, 10)]) is None
    assert calculate_order_eta(None, None, [(r, 10)]) is None


def test_stored_coordinate_pair_takes_priority_over_neighbourhood_reference() -> None:
    assert select_eta_reference_coordinates(
        "Pune", "Near Baner", 18.52, 73.85
    ) == (18.52, 73.85)


def test_partial_stored_coordinates_use_neighbourhood_reference() -> None:
    from app.services.neighbourhood_coordinates import load_neighbourhood_coordinates

    expected = tuple(load_neighbourhood_coordinates()["Pune"]["Baner"])

    assert select_eta_reference_coordinates("Pune", "Near Baner", 18.52, None) == expected


def test_missing_match_or_unknown_city_keeps_eta_unavailable() -> None:
    assert select_eta_reference_coordinates("Pune", "No known neighbourhood", None, None) is None
    assert select_eta_reference_coordinates("Jaipur", "Near Baner", None, None) is None
