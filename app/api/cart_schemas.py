from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


PositiveQuantity = Annotated[int, Field(strict=True, ge=1)]


class AddCartItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: Annotated[str, Field(pattern=r"^D\d{4}$")]
    quantity: PositiveQuantity


class UpdateCartItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: PositiveQuantity


class CartItemResponse(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    rating: Decimal

    @field_serializer("unit_price", "subtotal", "rating")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class CartResponse(BaseModel):
    cart_id: UUID | None
    status: str | None
    items: list[CartItemResponse]
    subtotal: Decimal
    total: Decimal

    @field_serializer("subtotal", "total")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)
