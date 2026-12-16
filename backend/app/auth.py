"""Argon2id password hashing, JWT access + refresh-token rotation, and RBAC dependencies."""

from datetime import datetime, timedelta, timezone
import hashlib
from typing import Callable
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Permission, RefreshToken, Role, RolePermission, User

bearer_scheme = HTTPBearer(auto_error=False)
_argon2 = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _argon2.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, bool]:
    """Verify password against Argon2id or legacy bcrypt hash.

    Returns (is_valid, needs_rehash_to_argon2).
    """
    if password_hash.startswith("$argon2"):
        try:
            valid = _argon2.verify(password_hash, password)
            return valid, _argon2.check_needs_rehash(password_hash)
        except VerifyMismatchError:
            return False, False
    # Legacy bcrypt fallback for existing seeded hashes
    try:
        valid = bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
        return valid, valid  # Upgrade legacy bcrypt to Argon2id on login
    except Exception:
        return False, False


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for storing refresh tokens and OTPs."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int, role: str) -> str:
    """Create a short-lived signed JWT access token."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(db: Session, user_id: int, role: str) -> str:
    """Create and persist a rotating refresh token."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    db.add(
        RefreshToken(
            user_id=user_id,
            jti=jti,
            token_hash=hash_token(token),
            expires_at=expire,
            created_at=now,
        )
    )
    return token


def _decode_access_user(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") not in (None, "access"):
            raise ValueError("Not an access token")
        user_id = int(payload.get("sub", 0))
    except (JWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    user = (
        db.query(User)
        .filter(User.id == user_id, User.is_deleted.is_(False))
        .first()
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode Bearer JWT and return the active User record."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return _decode_access_user(credentials.credentials, db)


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return the authenticated user if a valid Bearer token is provided, else None."""
    if not credentials:
        return None
    try:
        return _decode_access_user(credentials.credentials, db)
    except HTTPException:
        return None


def require_role(*allowed_roles: str) -> Callable[[User], User]:
    """Return a FastAPI dependency that enforces one of the allowed user roles."""

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to roles: {', '.join(allowed_roles)}",
            )
        return current_user

    return dependency


def require_permission(permission_code: str) -> Callable[[User, Session], User]:
    """Enforce fine-grained RBAC permission mapped to the user's backend role."""

    def dependency(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role == "admin":
            return current_user
        has_perm = (
            db.query(RolePermission)
            .join(Role, Role.id == RolePermission.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .filter(Role.name == current_user.role, Permission.code == permission_code)
            .first()
        )
        if not has_perm:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return current_user

    return dependency
