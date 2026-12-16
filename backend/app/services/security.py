"""Security utilities: rate limiting, audit logging, notifications, and safe file uploads."""

from collections import defaultdict, deque
from datetime import datetime, timezone
import os
from pathlib import Path
import threading
import time
import uuid

from fastapi import HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AuditLog, Notification


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter keyed by client IP + bucket."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        """Raise HTTP 429 if the key exceeds max_requests in window_seconds."""
        if settings.ENVIRONMENT == "testing" and not key.startswith("strict_test:"):
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._events[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a minute and try again.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request | None) -> str:
    """Extract client IP safely without trusting arbitrary headers blindly."""
    if not request:
        return "internal"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def log_audit(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    ip_address: str | None = None,
    details: str = "",
    severity: str = "info",
) -> None:
    """Append an immutable audit log entry (privacy-aware: never store secrets or tokens)."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        details=details[:1000],
        severity=severity,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)


def create_notification(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    category: str = "general",
    link: str | None = None,
) -> Notification:
    """Create an in-app notification for a user."""
    notif = Notification(
        user_id=user_id,
        title=title[:140],
        message=message[:300],
        category=category,
        link=link,
        created_at=datetime.now(timezone.utc),
    )
    db.add(notif)
    return notif


ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_DOC_EXTS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_DOC_MIMES = {"application/pdf", "image/jpeg", "image/png"}


async def save_validated_upload(
    file: UploadFile,
    *,
    subdir: str,
    allowed_exts: set[str],
    allowed_mimes: set[str],
    max_mb: int | None = None,
) -> tuple[str, str, str]:
    """Validate extension, MIME type, and file size before writing to local upload storage."""
    max_bytes = (max_mb or settings.MAX_UPLOAD_MB) * 1024 * 1024
    original_name = os.path.basename(file.filename or "upload")
    ext = Path(original_name).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}",
        )
    content_type = (file.content_type or "").lower()
    if content_type not in allowed_mimes:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported MIME type '{content_type}'. Allowed: {', '.join(sorted(allowed_mimes))}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {max_mb or settings.MAX_UPLOAD_MB} MB",
        )

    target_dir = Path(settings.UPLOAD_DIR) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    target_path = target_dir / safe_name
    target_path.write_bytes(data)

    rel_url = f"/api/uploads/{subdir}/{safe_name}"
    return rel_url, original_name[:200], content_type
