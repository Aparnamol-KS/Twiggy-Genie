from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_serializer


class RestaurantSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    latitude: Decimal
    longitude: Decimal
    rating: Decimal
    open_hours: str
    is_open: bool
    price_band: int

    @field_serializer("latitude", "longitude", "rating")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class DishDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: Decimal
    prep_minutes: int
    rating: Decimal

    @field_serializer("price", "rating")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class RestaurantMenu(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[DishDetails]
