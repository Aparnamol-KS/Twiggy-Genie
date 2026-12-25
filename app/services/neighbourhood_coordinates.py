"""Load and validate the neighbourhood coordinate dataset."""

import json
import re
from pathlib import Path
from typing import TypeAlias


SUPPORTED_CITIES = frozenset(
    {"Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"}
)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_PATH = PROJECT_ROOT / "neighbourhood_coordinates_data.json"

Coordinates: TypeAlias = dict[str, dict[str, list[int | float]]]


def load_neighbourhood_coordinates(path: Path = DEFAULT_DATA_PATH) -> Coordinates:
    """Read the root dataset and return its original city/neighbourhood structure.

    Raises a descriptive error for missing, malformed, or invalid data. The
    optional path makes invalid-dataset cases straightforward to test.
    """
    try:
        with path.open(encoding="utf-8") as data_file:
            data = json.load(data_file)
    except OSError as exc:
        raise ValueError(f"Could not read neighbourhood coordinates file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Neighbourhood coordinates file '{path}' contains invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ValueError("Neighbourhood coordinates root must be an object of city entries")

    missing_cities = SUPPORTED_CITIES - data.keys()
    if missing_cities:
        missing = ", ".join(sorted(missing_cities))
        raise ValueError(f"Neighbourhood coordinates are missing supported cities: {missing}")

    for city, neighbourhoods in data.items():
        if not isinstance(city, str):
            raise ValueError("Neighbourhood coordinate city names must be strings")
        if not isinstance(neighbourhoods, dict):
            raise ValueError(f"Neighbourhood entries for {city} must be an object")
        for neighbourhood, coordinates in neighbourhoods.items():
            label = f"{city}.{neighbourhood}"
            if not isinstance(coordinates, list) or len(coordinates) != 2:
                raise ValueError(f"{label} must contain exactly [latitude, longitude]")
            latitude, longitude = coordinates
            if any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                for value in coordinates
            ):
                raise ValueError(f"{label} latitude and longitude must be numeric")
            if not -90 <= latitude <= 90:
                raise ValueError(f"{label} latitude must be between -90 and 90")
            if not -180 <= longitude <= 180:
                raise ValueError(f"{label} longitude must be between -180 and 180")

    return data


def match_neighbourhood_reference(
    city: str | None, address: str | None
) -> tuple[float, float] | None:
    """Find a neighbourhood coordinate mentioned in an address for its city.

    Names must occur as whole tokens, with punctuation and whitespace allowed
    around them. If several names match, the longest name wins; ties use the
    case-folded name and then original spelling in ascending order.
    """
    if not city or not address or not address.strip():
        return None

    data = load_neighbourhood_coordinates()
    city_key = next((name for name in data if name.casefold() == city.casefold()), None)
    if city_key is None:
        return None

    matches = [
        (name, coordinates)
        for name, coordinates in data[city_key].items()
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", address, flags=re.IGNORECASE)
    ]
    if not matches:
        return None

    name, coordinates = min(
        matches,
        key=lambda match: (-len(match[0]), match[0].casefold(), match[0]),
    )
    return float(coordinates[0]), float(coordinates[1])
