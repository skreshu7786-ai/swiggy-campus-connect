"""Payment order creation, signature verification, webhook verification, and payment history."""

from datetime import datetime, timezone
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_role
from app.config import settings
from app.database import get_db
from app.models import GroupOrder, GroupOrderMember, Order, Payment, Refund, User
from app.schemas import PaymentCreateOrderRequest, PaymentOut, PaymentVerifyRequest
from app.services.payments import (
    compute_razorpay_signature,
    create_gateway_order,
    finalize_captured_payment,
    verify_razorpay_signature,
    verify_webhook_signature,
)
from app.services.security import get_client_ip, log_audit

router = APIRouter(prefix="/api/payments", tags=["Payments (Razorpay Sandbox)"])


@router.get("/config")
def get_payment_config():
    """Expose non-secret payment gateway mode and public key availability."""
    return {
        "gateway": "razorpay",
        "sandbox_mode": not settings.is_razorpay_live_configured,
        "key_id": settings.RAZORPAY_KEY_ID if settings.is_razorpay_live_configured else "rzp_sandbox_demo",
        "currency": "INR",
        "label": "SANDBOX MODE (No real money charged)" if not settings.is_razorpay_live_configured else "LIVE",
    }


@router.post("/create-order")
def create_payment_order_endpoint(
    payload: PaymentCreateOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a payment gateway order for an individual order or a group order participant share."""
    if not payload.order_id and not payload.group_order_id:
        raise HTTPException(status_code=400, detail="Provide either order_id or group_order_id")

    if payload.order_id:
        order = db.query(Order).filter(Order.id == payload.order_id).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.user_id != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Not authorized to pay for this order")
        if order.payment_status == "paid":
            raise HTTPException(status_code=400, detail="Order is already paid")
        if order.status in ("cancelled", "refund_pending", "refunded"):
            raise HTTPException(status_code=400, detail="Cannot pay for a cancelled order")
        amount = order.total_amount
    else:
        grp = db.query(GroupOrder).filter(GroupOrder.id == payload.group_order_id).first()
        if not grp:
            raise HTTPException(status_code=404, detail="Group order not found")
        member = (
            db.query(GroupOrderMember)
            .filter(
                GroupOrderMember.group_order_id == grp.id,
                GroupOrderMember.user_id == current_user.id,
            )
            .first()
        )
        if not member:
            raise HTTPException(status_code=403, detail="Join the group order before paying your share")
        if member.payment_status == "paid":
            raise HTTPException(status_code=400, detail="Your group share is already paid")
        if member.share_amount <= 0:
            raise HTTPException(status_code=400, detail="Your share amount is ₹0; add items first")
        amount = member.share_amount

    payment = create_gateway_order(
        db,
        user=current_user,
        amount=amount,
        order_id=payload.order_id,
        group_order_id=payload.group_order_id,
        idempotency_key=payload.idempotency_key,
    )
    db.commit()
    db.refresh(payment)
    return {
        "payment": PaymentOut.model_validate(payment),
        "sandbox_mode": payment.is_sandbox,
        "mode_label": "SANDBOX MODE" if payment.is_sandbox else "LIVE",
        "key_id": settings.RAZORPAY_KEY_ID if not payment.is_sandbox else "rzp_sandbox_demo",
    }


@router.post("/sandbox/authorize")
def sandbox_gateway_authorize(
    gateway_order_id: str,
    simulate_failure: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Simulate the Razorpay Sandbox gateway step, returning a signed payload for backend /verify."""
    if settings.is_razorpay_live_configured:
        raise HTTPException(status_code=403, detail="Sandbox simulation disabled in live payment mode")

    payment = (
        db.query(Payment)
        .filter(Payment.gateway_order_id == gateway_order_id, Payment.user_id == current_user.id)
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if payment.status == "captured":
        raise HTTPException(status_code=400, detail="Payment already captured")

    if simulate_failure:
        return {
            "gateway_order_id": payment.gateway_order_id,
            "gateway_payment_id": f"pay_sbx_fail_{uuid.uuid4().hex[:10]}",
            "gateway_signature": "invalid_failed_tx",
            "simulate_failure": True,
            "sandbox_mode": True,
        }

    pay_id = f"pay_sbx_{uuid.uuid4().hex[:12]}"
    sig = compute_razorpay_signature(payment.gateway_order_id, pay_id)
    return {
        "gateway_order_id": payment.gateway_order_id,
        "gateway_payment_id": pay_id,
        "gateway_signature": sig,
        "simulate_failure": False,
        "sandbox_mode": True,
    }


@router.post("/verify", response_model=PaymentOut)
def verify_payment(
    payload: PaymentVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify Razorpay/Sandbox HMAC signature on the backend before marking any order paid."""
    payment = (
        db.query(Payment)
        .filter(Payment.gateway_order_id == payload.gateway_order_id)
        .with_for_update()
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if payment.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to verify this payment")

    if payment.status == "captured":
        return payment

    if payload.simulate_failure:
        payment.status = "failed"
        payment.gateway_payment_id = payload.gateway_payment_id
        payment.failure_reason = "Simulated payment failure in sandbox"
        if payment.order_id:
            order = db.query(Order).filter(Order.id == payment.order_id).first()
            if order:
                order.payment_status = "failed"
        log_audit(
            db,
            user_id=current_user.id,
            action="payment_failed",
            resource_type="payment",
            resource_id=payment.id,
            ip_address=get_client_ip(request),
            details="Payment marked failed by gateway callback",
            severity="warning",
        )
        db.commit()
        raise HTTPException(status_code=402, detail="Payment failed at gateway. Please retry.")

    if not verify_razorpay_signature(
        payload.gateway_order_id, payload.gateway_payment_id, payload.gateway_signature
    ):
        payment.status = "failed"
        payment.failure_reason = "HMAC signature mismatch"
        log_audit(
            db,
            user_id=current_user.id,
            action="payment_signature_forged",
            resource_type="payment",
            resource_id=payment.id,
            ip_address=get_client_ip(request),
            details="Invalid payment signature rejected",
            severity="critical",
        )
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid payment signature")

    payment.gateway_payment_id = payload.gateway_payment_id
    payment.gateway_signature = payload.gateway_signature
    payment.status = "captured"
    payment.updated_at = datetime.now(timezone.utc)

    finalize_captured_payment(db, payment, actor_user_id=current_user.id)
    db.commit()
    db.refresh(payment)
    return payment


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    """Verify payment gateway webhook HMAC signature and reconcile payment status."""
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_razorpay_signature):
        log_audit(
            db,
            user_id=None,
            action="webhook_signature_invalid",
            resource_type="payment_webhook",
            ip_address=get_client_ip(request),
            details="Rejected webhook with invalid X-Razorpay-Signature",
            severity="critical",
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    data = json.loads(raw_body.decode("utf-8"))
    event = data.get("event", "")
    entity = data.get("payload", {}).get("payment", {}).get("entity", {})
    gw_order_id = entity.get("order_id")
    gw_pay_id = entity.get("id")

    if not gw_order_id:
        return {"status": "ignored", "reason": "No order_id in webhook payload"}

    payment = (
        db.query(Payment)
        .filter(Payment.gateway_order_id == gw_order_id)
        .with_for_update()
        .first()
    )
    if not payment:
        return {"status": "ignored", "reason": "Payment record not found"}

    if event == "payment.captured" and payment.status != "captured":
        payment.gateway_payment_id = gw_pay_id or payment.gateway_payment_id
        payment.status = "captured"
        payment.webhook_verified = True
        finalize_captured_payment(db, payment, actor_user_id=payment.user_id)
        db.commit()
    elif event == "payment.failed" and payment.status != "captured":
        payment.status = "failed"
        payment.webhook_verified = True
        payment.failure_reason = entity.get("error_description", "Webhook reported failure")
        db.commit()

    return {"status": "ok", "event": event, "payment_id": payment.id}


@router.get("/my", response_model=list[PaymentOut])
def my_payment_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return authenticated user's payment transactions."""
    return (
        db.query(Payment)
        .filter(Payment.user_id == current_user.id)
        .order_by(Payment.created_at.desc())
        .limit(50)
        .all()
    )


@router.get("/admin/overview")
def admin_payments_overview(
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Monitor all platform payments, refunds, and restaurant settlements."""
    payments = db.query(Payment).order_by(Payment.created_at.desc()).limit(50).all()
    refunds = db.query(Refund).order_by(Refund.created_at.desc()).limit(30).all()
    return {
        "sandbox_mode": not settings.is_razorpay_live_configured,
        "payments": [PaymentOut.model_validate(p) for p in payments],
        "refunds": [
            {
                "id": r.id,
                "payment_id": r.payment_id,
                "order_id": r.order_id,
                "amount": r.amount,
                "reason": r.reason,
                "status": r.status,
                "gateway_refund_id": r.gateway_refund_id,
                "created_at": r.created_at,
            }
            for r in refunds
        ],
    }
