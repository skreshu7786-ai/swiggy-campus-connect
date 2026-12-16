"""Razorpay-compatible payment gateway & HMAC verification service (Sandbox + Live-ready)."""

from datetime import datetime, timezone
import hashlib
import hmac
import uuid

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    GroupOrder,
    GroupOrderMember,
    Order,
    OrderStatusHistory,
    Payment,
    Refund,
    User,
)
from app.services.security import create_notification, log_audit


def _active_signing_secret() -> str:
    """Return Razorpay secret if configured, else sandbox HMAC secret."""
    if settings.RAZORPAY_KEY_SECRET.strip():
        return settings.RAZORPAY_KEY_SECRET.strip()
    return settings.RAZORPAY_WEBHOOK_SECRET


def compute_razorpay_signature(gateway_order_id: str, gateway_payment_id: str) -> str:
    """Compute HMAC-SHA256 signature matching Razorpay's order_id|payment_id specification."""
    payload = f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8")
    return hmac.new(_active_signing_secret().encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_razorpay_signature(
    gateway_order_id: str, gateway_payment_id: str, provided_signature: str
) -> bool:
    """Constant-time verification of payment signature."""
    expected = compute_razorpay_signature(gateway_order_id, gateway_payment_id)
    return hmac.compare_digest(expected, provided_signature.strip())


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """Verify Razorpay webhook X-Razorpay-Signature header using HMAC-SHA256."""
    secret = settings.RAZORPAY_WEBHOOK_SECRET.strip()
    if not secret or not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def create_gateway_order(
    db: Session,
    *,
    user: User,
    amount: float,
    order_id: int | None = None,
    group_order_id: int | None = None,
    idempotency_key: str | None = None,
) -> Payment:
    """Create a Payment record with idempotency protection and settlement breakdown."""
    if idempotency_key:
        existing = (
            db.query(Payment)
            .filter(Payment.idempotency_key == idempotency_key, Payment.user_id == user.id)
            .first()
        )
        if existing:
            return existing

    is_sandbox = not settings.is_razorpay_live_configured
    prefix = "order_sbx_" if is_sandbox else "order_rzp_"
    gateway_order_id = f"{prefix}{uuid.uuid4().hex[:14]}"

    platform_fee = round(amount * 0.05, 2)
    settlement = round(max(amount - platform_fee, 0.0), 2)

    payment = Payment(
        order_id=order_id,
        group_order_id=group_order_id,
        user_id=user.id,
        gateway="razorpay_sandbox" if is_sandbox else "razorpay_live",
        gateway_order_id=gateway_order_id,
        amount=round(amount, 2),
        currency="INR",
        status="created",
        is_sandbox=is_sandbox,
        webhook_verified=False,
        idempotency_key=idempotency_key,
        platform_fee=platform_fee,
        restaurant_settlement_amount=settlement,
        settlement_status="pending",
    )
    db.add(payment)
    db.flush()
    return payment


def finalize_captured_payment(db: Session, payment: Payment, *, actor_user_id: int) -> None:
    """Apply verified payment capture effects atomically on Order or GroupOrderMember."""
    now = datetime.now(timezone.utc)
    if payment.order_id:
        order = db.query(Order).filter(Order.id == payment.order_id).with_for_update().first()
        if order:
            order.payment_status = "paid"
            if order.status == "pending":
                prev = order.status
                order.status = "confirmed"
                db.add(
                    OrderStatusHistory(
                        order_id=order.id,
                        from_status=prev,
                        to_status="confirmed",
                        changed_by_user_id=actor_user_id,
                        notes=f"Payment captured ({payment.gateway_payment_id})",
                    )
                )
            create_notification(
                db,
                user_id=order.user_id,
                title="Payment Confirmed",
                message=f"Payment of ₹{payment.amount:.2f} verified for order {order.order_code}.",
                category="payment",
                link="/orders",
            )

    if payment.group_order_id:
        grp = db.query(GroupOrder).filter(GroupOrder.id == payment.group_order_id).first()
        member = (
            db.query(GroupOrderMember)
            .filter(
                GroupOrderMember.group_order_id == payment.group_order_id,
                GroupOrderMember.user_id == payment.user_id,
            )
            .with_for_update()
            .first()
        )
        if member:
            member.payment_status = "paid"
            member.payment_reference = payment.gateway_payment_id
            member.paid_at = now
        if grp:
            create_notification(
                db,
                user_id=grp.host_user_id,
                title="Group Member Paid Share",
                message=f"A participant paid ₹{payment.amount:.2f} for group '{grp.title}'.",
                category="group_order",
                link="/group-order",
            )

    log_audit(
        db,
        user_id=actor_user_id,
        action="payment_captured",
        resource_type="payment",
        resource_id=payment.id,
        details=f"Verified {payment.gateway} payment {payment.gateway_payment_id} for ₹{payment.amount}",
    )


def create_refund_for_order(
    db: Session,
    *,
    order: Order,
    reason: str,
    processed_by_user_id: int,
) -> Refund | None:
    """Create and process (in sandbox) a refund record for a paid cancelled order."""
    payment = (
        db.query(Payment)
        .filter(Payment.order_id == order.id, Payment.status == "captured")
        .first()
    )
    if not payment:
        return None

    now = datetime.now(timezone.utc)
    refund = Refund(
        payment_id=payment.id,
        order_id=order.id,
        amount=payment.amount,
        reason=reason[:250],
        status="processed" if payment.is_sandbox else "pending",
        gateway_refund_id=f"rfnd_sbx_{uuid.uuid4().hex[:12]}" if payment.is_sandbox else None,
        processed_by_user_id=processed_by_user_id,
        created_at=now,
        processed_at=now if payment.is_sandbox else None,
    )
    payment.status = "refunded" if payment.is_sandbox else "captured"
    order.payment_status = "refunded" if payment.is_sandbox else "refund_pending"
    db.add(refund)
    return refund
