from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.schemas import (
    AuthResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegistrationRequest,
    SafeUserProfile,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db


router = APIRouter(prefix="/api/auth", tags=["authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegistrationRequest, session: Session = Depends(get_db)) -> AuthResponse:
    email = str(payload.email)
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        city=payload.city,
        address=payload.address,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
    )
    session.add(user)
    try:
        session.flush()
        token = create_access_token(user.id)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from error

    session.refresh(user)
    return AuthResponse(user=SafeUserProfile.model_validate(user), access_token=token)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, session: Session = Depends(get_db)) -> AuthResponse:
    user = session.scalar(select(User).where(User.email == str(payload.email)))
    if user is None or user.password_hash is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthResponse(
        user=SafeUserProfile.model_validate(user),
        access_token=create_access_token(user.id),
    )


@router.get("/me", response_model=SafeUserProfile)
def read_current_user(user: User = Depends(get_current_user)) -> SafeUserProfile:
    return SafeUserProfile.model_validate(user)


@router.patch("/me", response_model=SafeUserProfile)
def update_current_user(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> SafeUserProfile:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Provide at least one field")

    if "budget" in changes:
        changes["default_budget"] = changes.pop("budget")
    for field, value in changes.items():
        setattr(user, field, value)

    session.commit()
    session.refresh(user)
    return SafeUserProfile.model_validate(user)
