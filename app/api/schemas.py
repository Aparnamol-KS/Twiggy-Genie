from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_serializer,
    field_validator,
)

from app.db.models import Diet


Allergen = Annotated[str, StringConstraints(min_length=1, max_length=80)]
Budget = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class RegistrationRequest(BaseModel):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=8, max_length=128)]
    city: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    address: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    diet: Diet
    allergens: list[Allergen] = Field(default_factory=list, max_length=50)
    budget: Budget | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class EvaluatorTokenRequest(BaseModel):
    diet: Diet
    allergens: list[Allergen] = Field(default_factory=list, max_length=50)
    city: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    budget: Budget


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    city: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
    address: Annotated[str, StringConstraints(min_length=1, max_length=500)] | None = None
    diet: Diet | None = None
    allergens: list[Allergen] | None = Field(default=None, max_length=50)
    budget: Budget | None = None

    @field_validator("city", "diet", "allergens")
    @classmethod
    def required_profile_fields_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("this field cannot be null")
        return value


class SafeUserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str | None
    email: EmailStr | None
    city: str
    address: str | None
    diet: Diet
    allergens: list[str]
    budget: Budget | None = Field(validation_alias="default_budget")

    @field_serializer("budget")
    def serialize_budget(self, value: Decimal | None) -> float | None:
        return None if value is None else float(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthResponse(TokenResponse):
    user: SafeUserProfile
