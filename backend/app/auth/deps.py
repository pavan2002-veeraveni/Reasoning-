from typing import Callable

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.permissions import has_permission
from app.auth.security import decode_access_token, hash_password
from app.config import get_settings
from app.db.database import get_db
from app.db.models import User
from app.errors import AuthenticationError

_bearer = HTTPBearer(auto_error=False)

DEMO_USERS: tuple[tuple[str, str, str, str], ...] = (
    ("admin@example.com", "System Administrator", "admin", "Admin@1234"),
    ("assessor@example.com", "Lead Assessor", "assessor", "Assessor@1234"),
    ("viewer@example.com", "Read-Only Viewer", "viewer", "Viewer@1234"),
)


def seed_default_users(db: Session) -> None:
    """Idempotently seed demo role accounts when SEED_DEMO_USERS is enabled."""
    if not get_settings().seed_demo_users:
        return
    created = False
    for email, full_name, role, password in DEMO_USERS:
        existing = db.scalar(select(User).where(User.email == email))
        if not existing:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(password),
                    is_active=True,
                )
            )
            created = True
    if created:
        db.commit()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail={"error_code": "unauthorized", "message": "Authentication required."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings = get_settings()
    try:
        claims = decode_access_token(credentials.credentials, secret_key=settings.auth_secret_key)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=401,
            detail={"error_code": exc.error_code, "message": exc.message},
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, claims["sub"])
    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail={"error_code": "unauthorized", "message": "User account is inactive or no longer exists."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_permission(permission: str) -> Callable[..., User]:
    def _checker(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user.role, permission):
            raise HTTPException(
                status_code=403,
                detail={
                    "error_code": "forbidden",
                    "message": f"Role '{user.role}' does not have permission '{permission}'.",
                },
            )
        return user

    return _checker
