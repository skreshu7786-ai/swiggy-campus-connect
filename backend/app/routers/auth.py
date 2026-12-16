"""Authentication, partner onboarding, OTP verification, password reset, and profile APIs."""

from datetime import datetime, timedelta, timezone
import secrets
import smtplib
from email.message import EmailMessage
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    hash_password,
    hash_token,
    verify_password,
)
from app.config import settings
from app.database import get_db
from app.models import (
    College,
    DeliveryPartnerProfile,
    LoyaltyTransaction,
    OtpVerification,
    Referral,
    RefreshToken,
    Restaurant,
    RestaurantVerification,
    User,
    Notification,
)
from app.schemas import (
    LoginRequest,
    LogoutRequest,
    OtpRequestSchema,
    OtpVerifyCollegeSchema,
    PartnerRegisterRequest,
    PasswordResetConfirmSchema,
    ProfileUpdateRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services.security import (
    ALLOWED_DOC_EXTS,
    ALLOWED_DOC_MIMES,
    create_notification,
    get_client_ip,
    log_audit,
    rate_limiter,
    save_validated_upload,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Security"])


def _compute_tier(points: int) -> str:
    if points >= 1000:
        return "Campus Legend"
    if points >= 600:
        return "Gold"
    if points >= 300:
        return "Silver"
    return "Bronze"


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key="scc_refresh_token",
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def _send_otp_email(recipient: str, otp_code: str, purpose: str) -> str:
    """Send OTP via SMTP if configured; otherwise return sandbox preview flag."""
    if not settings.is_smtp_configured:
        return "sandbox"
    try:
        msg = EmailMessage()
        msg["Subject"] = f"Swiggy Campus Connect OTP ({purpose.replace('_', ' ').title()})"
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = recipient
        msg.set_content(
            f"Your Swiggy Campus Connect verification code is: {otp_code}\n"
            f"This code expires in 10 minutes. Do not share it with anyone."
        )
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=5) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return "smtp"
    except Exception:
        return "sandbox_fallback"


def _issue_tokens(db: Session, user: User, response: Response) -> TokenResponse:
    access = create_access_token(user.id, user.role)
    refresh = create_refresh_token(db, user.id, user.role)
    _set_refresh_cookie(response, refresh)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_student(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Public student registration. Admin accounts can NEVER be created publicly."""
    ip = get_client_ip(request)
    rate_limiter.check(f"register:{ip}", max_requests=10, window_seconds=60)

    if payload.role == "admin":
        log_audit(
            db,
            user_id=None,
            action="blocked_admin_public_register",
            resource_type="user",
            ip_address=ip,
            details=f"Attempted public admin registration for {payload.email}",
            severity="critical",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts cannot be created through public registration.",
        )

    if payload.role != "student":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Partner registration must use /api/auth/register-partner for onboarding and approval.",
        )

    cleaned_email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == cleaned_email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")

    if payload.college_id:
        college = db.query(College).filter(College.id == payload.college_id).first()
        if not college:
            raise HTTPException(status_code=404, detail="Selected college not found")

    first_name_part = "".join(c for c in payload.name.split()[0].upper() if c.isalnum())[:5] or "CAMP"
    ref_code = f"{first_name_part}{uuid.uuid4().hex[:4].upper()}"
    starting_points = 100

    referrer = None
    if payload.referral_code:
        code_clean = payload.referral_code.strip().upper()
        referrer = (
            db.query(User)
            .filter(User.referral_code == code_clean, User.is_active.is_(True))
            .first()
        )
        if not referrer:
            raise HTTPException(status_code=400, detail="Invalid referral code")
        if referrer.email == cleaned_email:
            raise HTTPException(status_code=400, detail="Self-referral is not allowed")
        starting_points += 50

    user = User(
        name=payload.name.strip(),
        email=cleaned_email,
        phone=payload.phone.strip() if payload.phone else None,
        password_hash=hash_password(payload.password),
        role="student",
        college_id=payload.college_id,
        college_email=(payload.college_email or cleaned_email).lower().strip(),
        is_verified=False,  # Requires OTP verification to prove college email ownership
        verification_status="pending",
        hostel_or_building=payload.hostel_or_building,
        dietary_preference=payload.dietary_preference,
        daily_budget=payload.daily_budget,
        loyalty_points=starting_points,
        loyalty_tier=_compute_tier(starting_points),
        referral_code=ref_code,
        referred_by=referrer.referral_code if referrer else None,
    )
    db.add(user)
    db.flush()

    db.add(
        LoyaltyTransaction(
            user_id=user.id,
            points=starting_points,
            tx_type="earn",
            description="Welcome bonus on Swiggy Campus Connect registration",
            reference_id=f"welcome:{user.id}",
        )
    )

    if referrer:
        db.add(
            Referral(
                referrer_user_id=referrer.id,
                referred_user_id=user.id,
                referral_code=referrer.referral_code,
                reward_points=100,
                status="credited",
            )
        )
        referrer.loyalty_points += 100
        referrer.loyalty_tier = _compute_tier(referrer.loyalty_points)
        db.add(
            LoyaltyTransaction(
                user_id=referrer.id,
                points=100,
                tx_type="referral",
                description=f"Referral reward for inviting {user.name}",
                reference_id=f"referral:{user.id}",
            )
        )
        create_notification(
            db,
            user_id=referrer.id,
            title="Referral Bonus Credited!",
            message=f"{user.name} joined using your code {referrer.referral_code}. +100 pts added!",
            category="rewards",
            link="/rewards",
        )

    create_notification(
        db,
        user_id=user.id,
        title="Verify Your College Email",
        message="Verify your college email via OTP to unlock student-exclusive coupons (+50 bonus pts).",
        category="verification",
        link="/",
    )
    log_audit(
        db,
        user_id=user.id,
        action="student_registered",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip,
        details=f"Registered student {user.email}",
    )

    token_resp = _issue_tokens(db, user, response)
    db.commit()
    return token_resp


@router.post("/register-partner", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_partner(
    payload: PartnerRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Secure onboarding for Restaurant Partners & Delivery Partners (pending Admin approval)."""
    ip = get_client_ip(request)
    rate_limiter.check(f"register_partner:{ip}", max_requests=8, window_seconds=60)

    cleaned_email = payload.email.lower().strip()
    if db.query(User).filter(User.email == cleaned_email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")

    college = db.query(College).filter(College.id == payload.college_id).first()
    if not college:
        raise HTTPException(status_code=404, detail="Selected college not found")

    if payload.role == "restaurant" and (not payload.restaurant_name or not payload.address):
        raise HTTPException(
            status_code=400,
            detail="Restaurant name and address are required for restaurant partner onboarding",
        )

    user = User(
        name=payload.name.strip(),
        email=cleaned_email,
        phone=payload.phone.strip() if payload.phone else None,
        password_hash=hash_password(payload.password),
        role=payload.role,
        college_id=payload.college_id,
        is_verified=False,
        verification_status="pending_approval",
        loyalty_points=0,
        loyalty_tier="Partner",
        referral_code=f"PRT{uuid.uuid4().hex[:6].upper()}",
    )
    db.add(user)
    db.flush()

    if payload.role == "restaurant":
        rest = Restaurant(
            owner_id=user.id,
            college_id=college.id,
            name=payload.restaurant_name.strip(),
            cuisine=(payload.cuisine or "Multi-Cuisine").strip(),
            description=f"Partner restaurant serving {college.short_name}",
            address=payload.address.strip(),
            phone=payload.phone,
            is_open=False,
            approval_status="pending",
            fssai_license=payload.fssai_license,
            gst_number=payload.gst_number,
        )
        db.add(rest)
    else:
        dp = DeliveryPartnerProfile(
            user_id=user.id,
            vehicle_type=(payload.vehicle_type or "bicycle").strip(),
            vehicle_number=payload.vehicle_number,
            license_number=payload.license_number,
            approval_status="pending",
            is_available=False,
        )
        db.add(dp)

    # Notify admins
    admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
    for admin in admins:
        create_notification(
            db,
            user_id=admin.id,
            title=f"New {payload.role.title()} Onboarding",
            message=f"{user.name} ({user.email}) submitted {payload.role} onboarding for approval.",
            category="admin_approval",
            link="/admin",
        )

    log_audit(
        db,
        user_id=user.id,
        action="partner_registered",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip,
        details=f"Partner ({payload.role}) registered, pending admin approval",
    )
    token_resp = _issue_tokens(db, user, response)
    db.commit()
    return token_resp


@router.post("/partner/upload-doc")
async def upload_partner_verification_doc(
    document_type: str = "fssai_or_id",
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload verification document (PDF/JPG/PNG, max 5MB) for Restaurant or Delivery partner."""
    if current_user.role not in ("restaurant", "delivery"):
        raise HTTPException(status_code=403, detail="Only restaurant or delivery partners can upload verification docs")

    rel_url, orig_name, mime = await save_validated_upload(
        file,
        subdir="partner_docs",
        allowed_exts=ALLOWED_DOC_EXTS,
        allowed_mimes=ALLOWED_DOC_MIMES,
    )

    if current_user.role == "restaurant":
        rest = db.query(Restaurant).filter(Restaurant.owner_id == current_user.id).first()
        if not rest:
            raise HTTPException(status_code=404, detail="Restaurant profile not found")
        rest.verification_doc_path = rel_url
        db.add(
            RestaurantVerification(
                restaurant_id=rest.id,
                document_type=document_type[:50],
                file_path=rel_url,
                original_filename=orig_name,
                mime_type=mime,
                status="pending",
            )
        )
    else:
        dp = db.query(DeliveryPartnerProfile).filter(DeliveryPartnerProfile.user_id == current_user.id).first()
        if not dp:
            raise HTTPException(status_code=404, detail="Delivery profile not found")
        dp.verification_doc_path = rel_url

    log_audit(
        db,
        user_id=current_user.id,
        action="partner_doc_uploaded",
        resource_type="verification_doc",
        resource_id=current_user.id,
        details=f"Uploaded {document_type} ({mime})",
    )
    db.commit()
    return {"message": "Verification document uploaded securely", "file_url": rel_url}


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Authenticate with email and password, enforce brute-force lockout, and issue rotated JWTs."""
    ip = get_client_ip(request)
    rate_limiter.check(f"login:{ip}", max_requests=settings.RATE_LIMIT_LOGIN_PER_MIN, window_seconds=60)

    cleaned_email = payload.email.lower().strip()
    user = (
        db.query(User)
        .filter(User.email == cleaned_email, User.is_deleted.is_(False))
        .first()
    )

    now = datetime.now(timezone.utc)
    if user and user.locked_until and user.locked_until > now:
        log_audit(
            db,
            user_id=user.id,
            action="login_locked_attempt",
            resource_type="user",
            resource_id=user.id,
            ip_address=ip,
            details="Attempted login during brute-force lockout",
            severity="warning",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to multiple failed login attempts. Try again later.",
        )

    valid_pw, needs_rehash = (
        verify_password(payload.password, user.password_hash) if user else (False, False)
    )
    if not user or not valid_pw:
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            log_audit(
                db,
                user_id=user.id,
                action="login_failed",
                resource_type="user",
                resource_id=user.id,
                ip_address=ip,
                details=f"Failed login attempt #{user.failed_login_attempts}",
                severity="warning",
            )
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is suspended or deactivated")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash:
        user.password_hash = hash_password(payload.password)

    log_audit(
        db,
        user_id=user.id,
        action="login_success",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip,
        details=f"Logged in as {user.role}",
    )
    token_resp = _issue_tokens(db, user, response)
    db.commit()
    return token_resp


@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = None,
    db: Session = Depends(get_db),
):
    """Rotate refresh token and issue a fresh short-lived access token."""
    raw_refresh = (payload.refresh_token if payload else None) or request.cookies.get("scc_refresh_token")
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="Refresh token required")

    try:
        decoded = jwt.decode(
            raw_refresh,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if decoded.get("type") != "refresh":
            raise ValueError("Invalid token type")
        user_id = int(decoded["sub"])
        jti = str(decoded["jti"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    token_row = db.query(RefreshToken).filter(RefreshToken.jti == jti).first()
    if not token_row or token_row.token_hash != hash_token(raw_refresh):
        raise HTTPException(status_code=401, detail="Refresh token not recognized")

    now = datetime.now(timezone.utc)
    if token_row.revoked_at is not None:
        # Refresh token reuse detected — revoke all active refresh tokens for safety
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now})
        log_audit(
            db,
            user_id=user_id,
            action="refresh_token_reuse_detected",
            resource_type="refresh_token",
            resource_id=jti,
            ip_address=get_client_ip(request),
            details="Revoked all user sessions due to rotated token replay",
            severity="critical",
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token already used or revoked")

    if token_row.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token expired")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True), User.is_deleted.is_(False)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not active")

    # Rotate token
    new_access = create_access_token(user.id, user.role)
    new_refresh = create_refresh_token(db, user.id, user.role)
    new_decoded = jwt.decode(new_refresh, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    token_row.revoked_at = now
    token_row.replaced_by_jti = new_decoded["jti"]
    _set_refresh_cookie(response, new_refresh)
    db.commit()

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = None,
    db: Session = Depends(get_db),
):
    """Revoke refresh token and clear auth cookie."""
    raw_refresh = (payload.refresh_token if payload else None) or request.cookies.get("scc_refresh_token")
    if raw_refresh:
        token_row = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_token(raw_refresh), RefreshToken.revoked_at.is_(None))
            .first()
        )
        if token_row:
            token_row.revoked_at = datetime.now(timezone.utc)
            log_audit(
                db,
                user_id=token_row.user_id,
                action="logout",
                resource_type="refresh_token",
                resource_id=token_row.jti,
                ip_address=get_client_ip(request),
            )
            db.commit()
    response.delete_cookie("scc_refresh_token")
    return {"message": "Logged out successfully"}


@router.post("/otp/request")
def request_otp(
    payload: OtpRequestSchema,
    request: Request,
    db: Session = Depends(get_db),
):
    """Generate a rate-limited, 10-minute expiring 6-digit OTP for college verification or password reset."""
    ip = get_client_ip(request)
    cleaned_email = payload.email.lower().strip()
    rate_limiter.check(f"otp:{ip}:{cleaned_email}", max_requests=settings.RATE_LIMIT_OTP_PER_MIN, window_seconds=60)

    user = db.query(User).filter(User.email == cleaned_email, User.is_deleted.is_(False)).first()

    if payload.purpose == "email_verify":
        if payload.college_id:
            college = db.query(College).filter(College.id == payload.college_id).first()
            if not college:
                raise HTTPException(status_code=404, detail="College not found")
            domain_valid = (
                cleaned_email.endswith(f"@{college.email_domain.lower()}")
                or cleaned_email.endswith(".edu")
                or cleaned_email.endswith(".ac.in")
            )
            if not domain_valid:
                raise HTTPException(
                    status_code=400,
                    detail=f"Please use a college email ending with @{college.email_domain}, .edu, or .ac.in",
                )
    elif payload.purpose == "password_reset":
        if not user:
            # Privacy-preserving response (do not enumerate accounts)
            return {
                "message": "If an account exists for that email, an OTP has been sent.",
                "delivery_mode": "smtp" if settings.is_smtp_configured else "sandbox",
                "expires_in_minutes": 10,
            }

    otp_code = f"{secrets.randbelow(1000000):06d}"
    now = datetime.now(timezone.utc)

    # Invalidate older unused OTPs for same email+purpose
    db.query(OtpVerification).filter(
        OtpVerification.email == cleaned_email,
        OtpVerification.purpose == payload.purpose,
        OtpVerification.used_at.is_(None),
    ).update({"used_at": now})

    db.add(
        OtpVerification(
            user_id=user.id if user else None,
            email=cleaned_email,
            purpose=payload.purpose,
            otp_hash=hash_token(otp_code),
            attempts=0,
            max_attempts=5,
            expires_at=now + timedelta(minutes=10),
        )
    )
    delivery_mode = _send_otp_email(cleaned_email, otp_code, payload.purpose)
    log_audit(
        db,
        user_id=user.id if user else None,
        action="otp_requested",
        resource_type="otp",
        ip_address=ip,
        details=f"OTP requested for {payload.purpose} ({delivery_mode})",
    )
    db.commit()

    resp = {
        "message": "Verification OTP sent (expires in 10 minutes).",
        "delivery_mode": delivery_mode,
        "expires_in_minutes": 10,
    }
    if settings.ENVIRONMENT != "production" and delivery_mode != "smtp":
        resp["sandbox_otp_preview"] = otp_code
    return resp


@router.post("/otp/verify-college-email", response_model=UserOut)
def verify_college_email_with_otp(
    payload: OtpVerifyCollegeSchema,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify student's college email using a valid 6-digit OTP and institutional domain check."""
    college = db.query(College).filter(College.id == payload.college_id).first()
    if not college:
        raise HTTPException(status_code=404, detail="College not found")

    cleaned = payload.college_email.lower().strip()
    domain_valid = (
        cleaned.endswith(f"@{college.email_domain.lower()}")
        or cleaned.endswith(".edu")
        or cleaned.endswith(".ac.in")
    )
    if not domain_valid:
        raise HTTPException(
            status_code=400,
            detail=f"Please use a valid college email ending with @{college.email_domain}, .edu, or .ac.in",
        )

    now = datetime.now(timezone.utc)
    otp_row = (
        db.query(OtpVerification)
        .filter(
            OtpVerification.email == cleaned,
            OtpVerification.purpose == "email_verify",
            OtpVerification.used_at.is_(None),
        )
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    if not otp_row:
        raise HTTPException(status_code=400, detail="No active OTP found. Request a new OTP first.")
    if otp_row.expires_at <= now:
        raise HTTPException(status_code=400, detail="OTP has expired. Request a new one.")
    if otp_row.attempts >= otp_row.max_attempts:
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded. Request a new OTP.")

    if otp_row.otp_hash != hash_token(payload.otp_code.strip()):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    otp_row.used_at = now
    current_user.college_id = college.id
    current_user.college_email = cleaned

    if not current_user.is_verified:
        already_bonus = (
            db.query(LoyaltyTransaction)
            .filter(
                LoyaltyTransaction.user_id == current_user.id,
                LoyaltyTransaction.reference_id == f"verify:{current_user.id}",
            )
            .first()
        )
        if not already_bonus:
            current_user.loyalty_points += 50
            current_user.loyalty_tier = _compute_tier(current_user.loyalty_points)
            db.add(
                LoyaltyTransaction(
                    user_id=current_user.id,
                    points=50,
                    tx_type="earn",
                    description="Student college email OTP verification bonus",
                    reference_id=f"verify:{current_user.id}",
                )
            )
    current_user.is_verified = True
    current_user.verification_status = "verified"

    log_audit(
        db,
        user_id=current_user.id,
        action="college_email_verified",
        resource_type="user",
        resource_id=current_user.id,
        ip_address=get_client_ip(request),
        details=f"Verified college email for {college.short_name}",
    )
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirmSchema,
    request: Request,
    db: Session = Depends(get_db),
):
    """Reset user password with a valid OTP and revoke all active refresh tokens."""
    cleaned_email = payload.email.lower().strip()
    now = datetime.now(timezone.utc)
    otp_row = (
        db.query(OtpVerification)
        .filter(
            OtpVerification.email == cleaned_email,
            OtpVerification.purpose == "password_reset",
            OtpVerification.used_at.is_(None),
        )
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    if not otp_row or otp_row.expires_at <= now:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    if otp_row.attempts >= otp_row.max_attempts:
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded")
    if otp_row.otp_hash != hash_token(payload.otp_code.strip()):
        otp_row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    user = db.query(User).filter(User.email == cleaned_email, User.is_deleted.is_(False)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    otp_row.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": now})

    log_audit(
        db,
        user_id=user.id,
        action="password_reset_completed",
        resource_type="user",
        resource_id=user.id,
        ip_address=get_client_ip(request),
        details="Password reset via OTP and existing sessions revoked",
    )
    db.commit()
    return {"message": "Password reset successful. Please sign in with your new password."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return current_user


@router.put("/me", response_model=UserOut)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update student campus preferences, budget, phone, or hostel details."""
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()
    if payload.college_id is not None:
        college = db.query(College).filter(College.id == payload.college_id).first()
        if not college:
            raise HTTPException(status_code=404, detail="College not found")
        current_user.college_id = payload.college_id
    if payload.college_email is not None:
        cleaned = payload.college_email.lower().strip()
        if cleaned != (current_user.college_email or "").lower():
            current_user.college_email = cleaned
            if current_user.role == "student":
                current_user.is_verified = False
                current_user.verification_status = "pending"
    if payload.hostel_or_building is not None:
        current_user.hostel_or_building = payload.hostel_or_building
    if payload.dietary_preference is not None:
        current_user.dietary_preference = payload.dietary_preference
    if payload.daily_budget is not None:
        current_user.daily_budget = payload.daily_budget

    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return recent notifications and unread count for the authenticated user."""
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    unread = sum(1 for n in items if not n.is_read)
    return {
        "unread_count": unread,
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "is_read": n.is_read,
                "link": n.link,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a single notification as read (ownership enforced)."""
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark all notifications for current user as read."""
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked read"}
