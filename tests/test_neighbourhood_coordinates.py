import json

import pytest

from app.services.neighbourhood_coordinates import (
    DEFAULT_DATA_PATH,
    SUPPORTED_CITIES,
    load_neighbourhood_coordinates,
    match_neighbourhood_reference,
)


def write_dataset(tmp_path, data):
    path = tmp_path / "neighbourhood_coordinates_data.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def valid_dataset():
    return {city: {"Central": [0, 0]} for city in SUPPORTED_CITIES}


def test_loads_project_root_dataset_with_supported_city_coordinates() -> None:
    data = load_neighbourhood_coordinates()

    assert DEFAULT_DATA_PATH.is_absolute()
    assert SUPPORTED_CITIES <= data.keys()
    assert all(data[city] for city in SUPPORTED_CITIES)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.pop("Pune"), "missing supported cities"),
        (lambda data: data.__setitem__("Pune", []), "entries for Pune must be an object"),
        (lambda data: data["Pune"].__setitem__("Central", [1]), "exactly"),
        (lambda data: data["Pune"].__setitem__("Central", [1, 2, 3]), "exactly"),
        (lambda data: data["Pune"].__setitem__("Central", [True, 2]), "must be numeric"),
        (lambda data: data["Pune"].__setitem__("Central", [91, 2]), "latitude must be"),
        (lambda data: data["Pune"].__setitem__("Central", [1, 181]), "longitude must be"),
    ],
)
def test_rejects_invalid_dataset(tmp_path, mutate, message) -> None:
    data = valid_dataset()
    mutate(data)
    path = write_dataset(tmp_path, data)

    with pytest.raises(ValueError, match=message):
        load_neighbourhood_coordinates(path)


def test_missing_file_raises_clear_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="Could not read neighbourhood coordinates file"):
        load_neighbourhood_coordinates(tmp_path / "missing.json")


@pytest.mark.parametrize(
    "city,neighbourhood",
    [
        ("Bengaluru", "Whitefield"),
        ("Chennai", "Adyar"),
        ("Delhi", "Dwarka"),
        ("Hyderabad", "Gachibowli"),
        ("Mumbai", "Andheri"),
        ("Pune", "Hinjawadi"),
    ],
)
def test_matches_neighbourhood_in_each_supported_city(city, neighbourhood) -> None:
    data = load_neighbourhood_coordinates()

    assert match_neighbourhood_reference(city, f"Near {neighbourhood} main road") == tuple(
        data[city][neighbourhood]
    )


def test_matching_is_case_insensitive() -> None:
    data = load_neighbourhood_coordinates()

    assert match_neighbourhood_reference("pUnE", "near hINJAWADI") == tuple(
        data["Pune"]["Hinjawadi"]
    )


def test_unrecognised_neighbourhood_returns_none() -> None:
    assert match_neighbourhood_reference("Pune", "Near the old bus depot") is None


def test_only_neighbourhoods_in_the_supplied_city_are_considered() -> None:
    assert match_neighbourhood_reference("Pune", "Near Whitefield") is None


def test_partial_word_does_not_match_neighbourhood_name() -> None:
    assert match_neighbourhood_reference("Bengaluru", "Address in Whitefielding") is None


def test_longest_matching_neighbourhood_name_wins() -> None:
    data = load_neighbourhood_coordinates()

    assert match_neighbourhood_reference("Bengaluru", "Whitefield, Electronic City") == tuple(
        data["Bengaluru"]["Electronic City"]
    )


@pytest.mark.parametrize("address", [None, "", "   "])
def test_empty_or_missing_address_returns_none(address) -> None:
    assert match_neighbourhood_reference("Pune", address) is None


def test_unknown_city_returns_none() -> None:
    assert match_neighbourhood_reference("Jaipur", "Near Whitefield") is None
