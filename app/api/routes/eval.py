from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import EvaluatorTokenRequest
from app.core.security import create_access_token
from app.db.models import User
from app.db.session import get_db


router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token")
def create_evaluator_token(
    payload: EvaluatorTokenRequest,
    session: Session = Depends(get_db),
) -> dict[str, str]:
    user = User(
        name=None,
        email=None,
        password_hash=None,
        address=None,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        default_budget=payload.budget,
    )
    session.add(user)
    session.flush()
    token = create_access_token(user.id)
    session.commit()
    return {"token": token}
