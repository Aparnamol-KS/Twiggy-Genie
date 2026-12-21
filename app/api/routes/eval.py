from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import EvaluatorTokenRequest
from app.core.security import create_access_token
from app.db.models import User
from app.db.session import get_db


# Fixed demo destinations near each city center; evaluator payload/response stay unchanged.
DEMO_DELIVERY_COORDINATES: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token")
def create_evaluator_token(
    payload: EvaluatorTokenRequest,
    session: Session = Depends(get_db),
) -> dict[str, str]:
    coordinates = DEMO_DELIVERY_COORDINATES.get(payload.city.strip().casefold())
    user = User(
        name=None,
        email=None,
        password_hash=None,
        address=None,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        default_budget=payload.budget,
        delivery_latitude=coordinates[0] if coordinates else None,
        delivery_longitude=coordinates[1] if coordinates else None,
    )
    session.add(user)
    session.flush()
    token = create_access_token(user.id)
    session.commit()
    return {"token": token}
