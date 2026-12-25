from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.db.models import OrderStatus


ConfirmationId = Annotated[UUID, Field()]


class PlaceOrderRequest(BaseModel):
    confirmation_id: ConfirmationId


class PreviewItem(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    @field_serializer("unit_price", "subtotal")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class OrderPreviewResponse(BaseModel):
    confirmation_id: UUID
    expires_at: datetime
    cart_id: UUID
    delivery_address: str
    items: list[PreviewItem]
    subtotal: Decimal
    total: Decimal
    eta_minutes: int | None
    eta_available: bool

    @field_serializer("subtotal", "total")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    @field_serializer("unit_price", "subtotal")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_number: UUID
    status: OrderStatus
    delivery_address: str
    total_amount: Decimal
    eta_minutes: int | None
    eta_available: bool
    items: list[OrderItemResponse]

    @field_serializer("total_amount")
    def serialize_decimal(self, value: Decimal) -> float:
        return float(value)


class OrderTrackingResponse(BaseModel):
    id: UUID
    status: OrderStatus
    eta_minutes: int | None
    eta_available: bool
