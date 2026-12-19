import hmac
import os
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, get_current_user, verify_password
from app.models.organization import User
from app.schemas.auth import TokenResponse, UserOut
from app.seed.bootstrap_demo_users import bootstrap_demo_users
from app.seed.seed_data import seed_database

router = APIRouter(prefix="/auth", tags=["Authentication"])
_bootstrap_completed = False
_bootstrap_data_completed = False


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserOut)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user


@router.post("/bootstrap-demo-users")
def run_bootstrap_demo_users(
    db: Annotated[Session, Depends(get_db)],
    x_bootstrap_secret: Annotated[Optional[str], Header()] = None,
) -> dict:
    global _bootstrap_completed
    expected_secret = os.getenv("BOOTSTRAP_SECRET")
    if not expected_secret:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if not x_bootstrap_secret or not hmac.compare_digest(x_bootstrap_secret, expected_secret):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid bootstrap secret")
    if _bootstrap_completed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Bootstrap already completed")

    try:
        result = bootstrap_demo_users(db=db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    _bootstrap_completed = True
    return result


@router.post("/bootstrap-demo-data")
def run_bootstrap_demo_data(
    db: Annotated[Session, Depends(get_db)],
    x_bootstrap_secret: Annotated[Optional[str], Header()] = None,
) -> dict:
    global _bootstrap_data_completed
    expected_secret = os.getenv("BOOTSTRAP_DATA_SECRET")
    if not expected_secret:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if not x_bootstrap_secret or not hmac.compare_digest(x_bootstrap_secret, expected_secret):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid bootstrap secret")
    if _bootstrap_data_completed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Operational data already bootstrapped")

    try:
        result = seed_database(db)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    except Exception:
        db.rollback()
        raise

    if result.get("status") == "already_seeded":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Operational data already seeded")

    _bootstrap_data_completed = True
    return result
