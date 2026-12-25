"""Straight-line demo ETA estimates; no traffic or routing data is used."""

from math import asin, ceil, cos, radians, sin, sqrt
from typing import Iterable

from app.core.config import settings
from app.db.models import Restaurant
from app.services.neighbourhood_coordinates import match_neighbourhood_reference

EARTH_RADIUS_KM = 6371.0
MIN_TRAVEL_MINUTES = 5


def select_eta_reference_coordinates(
    city: str | None,
    address: str | None,
    delivery_latitude: float | None,
    delivery_longitude: float | None,
) -> tuple[float, float] | None:
    """Choose stored delivery coordinates or an address-matched ETA reference."""
    if delivery_latitude is not None and delivery_longitude is not None:
        return float(delivery_latitude), float(delivery_longitude)
    return match_neighbourhood_reference(city, address)


def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance between two coordinates in kilometers."""
    d_lat = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(min(1.0, a)))


def calculate_group_etas(
    customer_latitude: float | None,
    customer_longitude: float | None,
    ordered_dishes: Iterable[tuple[Restaurant, int]],
) -> dict[str, int] | None:
    """Map restaurant IDs to ETAs, using the longest dish prep time per restaurant."""
    if customer_latitude is None or customer_longitude is None:
        return None

    group_prep: dict[str, tuple[Restaurant, int]] = {}
    for restaurant, prep_minutes in ordered_dishes:
        existing = group_prep.get(restaurant.id)
        if existing is None or prep_minutes > existing[1]:
            group_prep[restaurant.id] = (restaurant, prep_minutes)

    result: dict[str, int] = {}
    speed = settings.eta_average_speed_kmh
    for restaurant_id, (restaurant, prep_minutes) in group_prep.items():
        distance = haversine_distance_km(
            customer_latitude,
            customer_longitude,
            float(restaurant.latitude),
            float(restaurant.longitude),
        )
        travel_minutes = max(MIN_TRAVEL_MINUTES, ceil(distance / speed * 60))
        result[restaurant_id] = prep_minutes + travel_minutes
    return result


def calculate_order_eta(
    customer_latitude: float | None,
    customer_longitude: float | None,
    ordered_dishes: Iterable[tuple[Restaurant, int]],
) -> int | None:
    """Return the time until every restaurant-group delivery is expected to finish."""
    group_etas = calculate_group_etas(customer_latitude, customer_longitude, ordered_dishes)
    return max(group_etas.values()) if group_etas else None
