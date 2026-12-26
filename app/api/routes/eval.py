import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.schemas import EvaluatorTokenRequest
from app.core.config import settings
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


@router.get("/database-identity")
def get_database_identity(
    preflight_secret: str | None = Header(default=None, alias="X-Evaluation-Preflight-Secret"),
    session: Session = Depends(get_db),
) -> dict[str, str]:
    """Return a keyed fingerprint only to the evaluator holding the shared secret."""
    configured_secret = settings.evaluation_preflight_secret
    if not configured_secret or not configured_secret.strip():
        raise HTTPException(status_code=503, detail="Evaluator preflight unavailable")
    if not preflight_secret or not hmac.compare_digest(preflight_secret, configured_secret):
        raise HTTPException(status_code=401, detail="Evaluator preflight authentication required")
    try:
        row = session.execute(text(
            "SELECT current_database() AS database_name, "
            "(SELECT system_identifier::text FROM pg_catalog.pg_control_system()) AS cluster_identifier"
        )).mappings().one()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database identity unavailable") from exc
    database_name = row["database_name"]
    cluster_identifier = row["cluster_identifier"]
    if not isinstance(database_name, str) or not database_name or not isinstance(cluster_identifier, str) or not cluster_identifier:
        raise HTTPException(status_code=503, detail="Database identity unavailable")
    identity_bytes = json.dumps(
        {"database_name": database_name, "cluster_identifier": cluster_identifier},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    fingerprint = hmac.new(configured_secret.encode("utf-8"), identity_bytes, hashlib.sha256).hexdigest()
    return {"identity_fingerprint": fingerprint}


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
