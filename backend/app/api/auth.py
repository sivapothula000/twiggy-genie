import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models.models import User, UserProfile
from app.schemas.schemas import (
    EvalTokenRequest,
    LoginRequest,
    ProfileResponse,
    ProfileUpdate,
    SignupRequest,
    TokenResponse,
)

router = APIRouter()


def profile_response(user: User) -> ProfileResponse:
    profile = user.profile
    return ProfileResponse(
        name=user.name,
        email=user.email,
        delivery_address=profile.delivery_address if profile else None,
        delivery_latitude=profile.delivery_latitude if profile else None,
        delivery_longitude=profile.delivery_longitude if profile else None,
        diet=profile.diet if profile else None,
        allergens=profile.allergens if profile and profile.allergens else [],
        default_budget=profile.default_budget if profile else None,
        city=profile.city if profile else None,
    )


@router.post("/api/auth/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(email=payload.email.lower(), name=payload.name, password_hash=hash_password(payload.password))
    user.profile = UserProfile(allergens=[])
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(token=create_access_token(str(user.id)))


@router.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenResponse(token=create_access_token(str(user.id)))


@router.get("/api/auth/me", response_model=ProfileResponse)
def me(user: User = Depends(get_current_user)):
    return profile_response(user)


@router.get("/api/profile", response_model=ProfileResponse)
def get_profile(user: User = Depends(get_current_user)):
    return profile_response(user)


@router.put("/api/profile", response_model=ProfileResponse)
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    fields_set = payload.model_fields_set
    if "name" in fields_set:
        user.name = payload.name
    if user.profile is None:
        user.profile = UserProfile(allergens=[])
    for field in (
        "delivery_address",
        "delivery_latitude",
        "delivery_longitude",
        "diet",
        "allergens",
        "default_budget",
        "city",
    ):
        if field in fields_set:
            setattr(user.profile, field, getattr(payload, field))
    db.add(user)
    db.commit()
    db.refresh(user)
    return profile_response(user)


@router.post("/api/eval/token", response_model=TokenResponse)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    email = f"eval-{uuid.uuid4()}@twiggy.local"
    user = User(
        email=email,
        name="Evaluation User",
        password_hash=hash_password(uuid.uuid4().hex),
    )
    user.profile = UserProfile(
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        default_budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(token=create_access_token(str(user.id)))
