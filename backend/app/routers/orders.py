"""Orders, persistent cart, QR pickup verification, invoice generation, and lifecycle management."""

import base64
from datetime import datetime, timedelta, timezone
import io
import secrets
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
import qrcode
from sqlalchemy.orm import Session

from app.auth import get_current_user, hash_token
from app.database import get_db
from app.models import (
    Cart,
    CartItem,
    ChallengeProgress,
    College,
    Coupon,
    CouponRedemption,
    DeliveryAssignment,
    DeliveryPartnerProfile,
    FoodInventory,
    LoyaltyTransaction,
    MenuItem,
    Order,
    OrderItem,
    OrderStatusHistory,
    PickupPoint,
    QrToken,
    Restaurant,
    SurplusItem,
    SystemSetting,
    User,
    WeeklyChallenge,
)
from app.schemas import (
    CartSyncRequest,
    CreateOrderRequest,
    OrderCancelRequest,
    OrderItemOut,
    OrderOut,
    OrderStatusHistoryOut,
    QrVerifyRequest,
)
from app.services.payments import create_refund_for_order
from app.services.security import create_notification, log_audit

router = APIRouter(prefix="/api/orders", tags=["Orders, Cart & QR Pickup"])

VALID_ORDER_STATUSES = {
    "pending",
    "confirmed",
    "accepted",
    "preparing",
    "ready_for_pickup",
    "assigned_to_delivery",
    "picked_up",
    "out_for_delivery",
    "at_pickup_point",
    "delivered",
    "cancelled",
    "refund_pending",
    "refunded",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"confirmed", "accepted", "cancelled"},
    "confirmed": {"accepted", "preparing", "cancelled"},
    "accepted": {"preparing", "cancelled"},
    "preparing": {"ready_for_pickup", "out_for_delivery", "cancelled"},
    "ready_for_pickup": {"assigned_to_delivery", "picked_up", "out_for_delivery"},
    "assigned_to_delivery": {"picked_up", "out_for_delivery"},
    "picked_up": {"out_for_delivery", "delivered"},
    "out_for_delivery": {"at_pickup_point", "delivered"},
    "at_pickup_point": {"delivered"},
    "cancelled": {"refund_pending", "refunded"},
    "refund_pending": {"refunded"},
    "delivered": set(),
    "refunded": set(),
}


def generate_qr_base64(token: str) -> str:
    """Render a PNG QR code encoded as a data URI for pickup verification."""
    img = qrcode.make(token)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _get_tax_rate(db: Session) -> float:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "gst_rate_percent").first()
    try:
        return float(setting.value) / 100.0 if setting else 0.05
    except ValueError:
        return 0.05


def serialize_order(order: Order, db: Session) -> OrderOut:
    """Hydrate order with restaurant, pickup point, status history, and QR image."""
    rest = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
    pp = db.query(PickupPoint).filter(PickupPoint.id == order.pickup_point_id).first()
    return OrderOut(
        id=order.id,
        order_code=order.order_code,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=rest.name if rest else None,
        college_id=order.college_id,
        pickup_point_id=order.pickup_point_id,
        pickup_point_name=pp.name if pp else None,
        delivery_partner_id=order.delivery_partner_id,
        group_order_id=order.group_order_id,
        order_type=order.order_type,
        status=order.status,
        payment_status=order.payment_status,
        subtotal=order.subtotal,
        discount_amount=order.discount_amount,
        tax_amount=order.tax_amount,
        delivery_fee=order.delivery_fee,
        total_amount=order.total_amount,
        coupon_code=order.coupon_code,
        qr_token=order.qr_token,
        qr_verified=order.qr_verified,
        qr_expires_at=order.qr_expires_at,
        qr_image_base64=generate_qr_base64(order.qr_token),
        estimated_arrival_mins=order.estimated_arrival_mins,
        notes=order.notes,
        created_at=order.created_at,
        items=[OrderItemOut.model_validate(i) for i in order.items],
        status_history=[OrderStatusHistoryOut.model_validate(h) for h in order.status_history],
    )


def _compute_tier(points: int) -> str:
    if points >= 1000:
        return "Campus Legend"
    if points >= 600:
        return "Gold"
    if points >= 300:
        return "Silver"
    return "Bronze"


def _award_order_loyalty(db: Session, user: User, order_total: float, order_id: int) -> None:
    ref_id = f"order:{order_id}"
    if (
        db.query(LoyaltyTransaction)
        .filter(LoyaltyTransaction.user_id == user.id, LoyaltyTransaction.reference_id == ref_id)
        .first()
    ):
        return  # Prevent duplicate reward crediting

    earned = max(int(order_total // 10), 5)
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        return
    locked_user.loyalty_points += earned
    locked_user.loyalty_tier = _compute_tier(locked_user.loyalty_points)

    db.add(
        LoyaltyTransaction(
            user_id=locked_user.id,
            points=earned,
            tx_type="earn",
            description=f"Earned {earned} points from campus order (₹{int(order_total)})",
            reference_id=ref_id,
        )
    )

    challenges = db.query(WeeklyChallenge).filter(WeeklyChallenge.is_active.is_(True)).all()
    for ch in challenges:
        prog = (
            db.query(ChallengeProgress)
            .filter(
                ChallengeProgress.user_id == locked_user.id,
                ChallengeProgress.challenge_id == ch.id,
            )
            .first()
        )
        if not prog:
            prog = ChallengeProgress(user_id=locked_user.id, challenge_id=ch.id, completed_orders=0)
            db.add(prog)
        prog.completed_orders += 1


def create_order_qr_and_delivery(
    db: Session, *, order: Order, restaurant: Restaurant, pickup: PickupPoint
) -> None:
    """Create replay-protected QrToken and DeliveryAssignment for an order."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=4)
    order.qr_expires_at = expires_at
    db.add(
        QrToken(
            order_id=order.id,
            token_hash=hash_token(order.qr_token),
            token_hint=f"...{order.qr_token[-6:]}",
            status="active",
            expires_at=expires_at,
            created_at=now,
        )
    )
    db.add(
        DeliveryAssignment(
            order_id=order.id,
            delivery_partner_id=order.delivery_partner_id,
            status="assigned" if order.delivery_partner_id else "unassigned",
            pickup_address=restaurant.address,
            drop_address=f"{pickup.name}, {pickup.landmark}",
            pickup_lat=restaurant.latitude,
            pickup_lng=restaurant.longitude,
            drop_lat=pickup.latitude,
            drop_lng=pickup.longitude,
            rider_earning=round(max(order.delivery_fee + 15.0, 25.0), 2),
            assigned_at=now,
        )
    )


# ========================
# PERSISTENT CART ROUTES
# ========================


@router.get("/cart")
def get_my_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve the authenticated user's persistent cart from PostgreSQL."""
    cart = db.query(Cart).filter(Cart.user_id == current_user.id).first()
    if not cart or not cart.items:
        return {"restaurant_id": None, "restaurant_name": None, "items": []}

    rest = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    items_out = []
    for ci in cart.items:
        if ci.surplus_item_id:
            si = db.query(SurplusItem).filter(SurplusItem.id == ci.surplus_item_id).first()
            if si:
                items_out.append(
                    {
                        "key": f"s-{si.id}",
                        "id": si.id,
                        "isSurplus": True,
                        "name": si.title,
                        "price": si.discounted_price,
                        "restaurant_id": si.restaurant_id,
                        "restaurant_name": rest.name if rest else "Partner",
                        "quantity": ci.quantity,
                    }
                )
        elif ci.menu_item_id:
            mi = db.query(MenuItem).filter(MenuItem.id == ci.menu_item_id).first()
            if mi:
                items_out.append(
                    {
                        "key": f"m-{mi.id}",
                        "id": mi.id,
                        "isSurplus": False,
                        "name": mi.name,
                        "price": mi.price,
                        "restaurant_id": mi.restaurant_id,
                        "restaurant_name": rest.name if rest else "Partner",
                        "quantity": ci.quantity,
                    }
                )
    return {
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": rest.name if rest else None,
        "items": items_out,
    }


@router.put("/cart")
def sync_my_cart(
    payload: CartSyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Persist user's shopping cart items in PostgreSQL."""
    cart = db.query(Cart).filter(Cart.user_id == current_user.id).first()
    if not cart:
        cart = Cart(user_id=current_user.id, restaurant_id=payload.restaurant_id)
        db.add(cart)
        db.flush()
    else:
        cart.restaurant_id = payload.restaurant_id
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()

    for entry in payload.items:
        if entry.surplus_item_id:
            si = db.query(SurplusItem).filter(SurplusItem.id == entry.surplus_item_id).first()
            if si:
                db.add(
                    CartItem(
                        cart_id=cart.id,
                        surplus_item_id=si.id,
                        quantity=entry.quantity,
                        unit_price=si.discounted_price,
                    )
                )
        elif entry.menu_item_id:
            mi = db.query(MenuItem).filter(MenuItem.id == entry.menu_item_id).first()
            if mi:
                db.add(
                    CartItem(
                        cart_id=cart.id,
                        menu_item_id=mi.id,
                        quantity=entry.quantity,
                        unit_price=mi.price,
                    )
                )
    db.commit()
    return {"message": "Cart synced", "item_count": len(payload.items)}


@router.delete("/cart")
def clear_my_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Clear the authenticated user's persistent cart."""
    cart = db.query(Cart).filter(Cart.user_id == current_user.id).first()
    if cart:
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
        cart.restaurant_id = None
        db.commit()
    return {"message": "Cart cleared"}


# ========================
# ORDER PLACEMENT & LIFECYCLE
# ========================


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: CreateOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Place an individual or surplus order inside a locked DB transaction."""
    if payload.idempotency_key:
        existing_order = (
            db.query(Order)
            .filter(Order.idempotency_key == payload.idempotency_key, Order.user_id == current_user.id)
            .first()
        )
        if existing_order:
            return serialize_order(existing_order, db)

    rest = (
        db.query(Restaurant)
        .filter(Restaurant.id == payload.restaurant_id, Restaurant.is_deleted.is_(False))
        .first()
    )
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    if rest.approval_status != "approved":
        raise HTTPException(status_code=400, detail="Restaurant is not approved to accept orders")
    if not rest.is_open:
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")

    pickup = (
        db.query(PickupPoint)
        .filter(PickupPoint.id == payload.pickup_point_id, PickupPoint.is_active.is_(True))
        .first()
    )
    if not pickup:
        raise HTTPException(status_code=404, detail="Pickup point not found")
    if pickup.college_id != rest.college_id:
        raise HTTPException(
            status_code=400,
            detail="Selected pickup point does not belong to the restaurant's campus",
        )

    now = datetime.now(timezone.utc)
    subtotal = 0.0
    line_items: list[OrderItem] = []

    for entry in payload.items:
        if entry.surplus_item_id:
            surplus = (
                db.query(SurplusItem)
                .filter(
                    SurplusItem.id == entry.surplus_item_id,
                    SurplusItem.restaurant_id == rest.id,
                    SurplusItem.is_active.is_(True),
                )
                .with_for_update()
                .first()
            )
            if not surplus:
                raise HTTPException(status_code=400, detail="Surplus item unavailable")
            if surplus.expires_at <= now:
                surplus.is_active = False
                raise HTTPException(status_code=400, detail="Surplus batch has expired")
            if surplus.safety_status != "approved" or not surplus.safety_checked:
                raise HTTPException(
                    status_code=400,
                    detail="Surplus item is awaiting campus food safety approval",
                )
            if surplus.quantity_available < entry.quantity:
                raise HTTPException(
                    status_code=400, detail="Insufficient surplus quantity available"
                )
            surplus.quantity_available -= entry.quantity
            if surplus.quantity_available == 0:
                surplus.is_active = False
            line_total = round(surplus.discounted_price * entry.quantity, 2)
            subtotal += line_total
            line_items.append(
                OrderItem(
                    surplus_item_id=surplus.id,
                    menu_item_id=surplus.menu_item_id,
                    item_name=surplus.title,
                    quantity=entry.quantity,
                    unit_price=surplus.discounted_price,
                    total_price=line_total,
                    ordered_by_user_id=current_user.id,
                )
            )
        elif entry.menu_item_id:
            mi = (
                db.query(MenuItem)
                .filter(
                    MenuItem.id == entry.menu_item_id,
                    MenuItem.restaurant_id == rest.id,
                    MenuItem.is_available.is_(True),
                    MenuItem.is_deleted.is_(False),
                )
                .with_for_update()
                .first()
            )
            if not mi:
                raise HTTPException(
                    status_code=400, detail=f"Menu item {entry.menu_item_id} unavailable"
                )
            inv = (
                db.query(FoodInventory)
                .filter(FoodInventory.menu_item_id == mi.id)
                .with_for_update()
                .first()
            )
            if inv:
                if inv.available_quantity < entry.quantity:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient stock for {mi.name} ({inv.available_quantity} left)",
                    )
                inv.available_quantity -= entry.quantity
                mi.stock_quantity = inv.available_quantity
            elif mi.stock_quantity < entry.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {mi.name}",
                )
            else:
                mi.stock_quantity -= entry.quantity

            mi.order_count += entry.quantity
            line_total = round(mi.price * entry.quantity, 2)
            subtotal += line_total
            line_items.append(
                OrderItem(
                    menu_item_id=mi.id,
                    item_name=mi.name,
                    quantity=entry.quantity,
                    unit_price=mi.price,
                    total_price=line_total,
                    ordered_by_user_id=current_user.id,
                )
            )
        else:
            raise HTTPException(status_code=400, detail="Each item needs menu_item_id or surplus_item_id")

    discount_amount = 0.0
    applied_coupon = None
    coupon_obj = None
    if payload.coupon_code:
        code_clean = payload.coupon_code.strip().upper()
        coupon_obj = (
            db.query(Coupon)
            .filter(Coupon.code == code_clean, Coupon.is_active.is_(True))
            .with_for_update()
            .first()
        )
        if not coupon_obj or coupon_obj.expires_at <= now:
            raise HTTPException(status_code=400, detail="Invalid or expired coupon code")
        if coupon_obj.college_id and coupon_obj.college_id != rest.college_id:
            raise HTTPException(status_code=400, detail="Coupon is not valid on this campus")
        if coupon_obj.student_only and current_user.role == "student" and not current_user.is_verified:
            raise HTTPException(
                status_code=403, detail="Verify your college email via OTP to apply student-exclusive coupons"
            )
        if coupon_obj.times_used >= coupon_obj.usage_limit:
            raise HTTPException(status_code=400, detail="Coupon usage limit reached")

        used_count = (
            db.query(CouponRedemption)
            .filter(
                CouponRedemption.coupon_id == coupon_obj.id,
                CouponRedemption.user_id == current_user.id,
                CouponRedemption.status == "used",
            )
            .count()
        )
        if used_count >= coupon_obj.per_user_limit:
            raise HTTPException(status_code=400, detail=f"You have already used coupon {coupon_obj.code}")

        # If points-cost coupon, ensure student unlocked it first
        if coupon_obj.points_cost > 0:
            unlocked = (
                db.query(CouponRedemption)
                .filter(
                    CouponRedemption.coupon_id == coupon_obj.id,
                    CouponRedemption.user_id == current_user.id,
                    CouponRedemption.status == "unlocked",
                )
                .first()
            )
            if not unlocked:
                raise HTTPException(
                    status_code=400,
                    detail=f"Redeem {coupon_obj.code} in Rewards first ({coupon_obj.points_cost} pts)",
                )

        if subtotal < coupon_obj.min_order_amount:
            raise HTTPException(
                status_code=400,
                detail=f"Minimum order ₹{int(coupon_obj.min_order_amount)} required for {coupon_obj.code}",
            )
        if coupon_obj.discount_type == "percent":
            discount_amount = min(
                round(subtotal * (coupon_obj.discount_value / 100.0), 2), coupon_obj.max_discount
            )
        else:
            discount_amount = min(coupon_obj.discount_value, coupon_obj.max_discount)
        applied_coupon = coupon_obj.code

    taxable = max(subtotal - discount_amount, 0.0)
    tax_amount = round(taxable * _get_tax_rate(db), 2)
    delivery_fee = rest.delivery_fee
    total_amount = round(taxable + tax_amount + delivery_fee, 2)

    # Pick an approved, available delivery partner on the same campus if present
    rider = (
        db.query(User)
        .outerjoin(DeliveryPartnerProfile, DeliveryPartnerProfile.user_id == User.id)
        .filter(
            User.role == "delivery",
            User.is_active.is_(True),
            User.is_deleted.is_(False),
            (User.college_id == rest.college_id) | (User.college_id.is_(None)),
            (DeliveryPartnerProfile.approval_status == "approved") | (DeliveryPartnerProfile.id.is_(None)),
            (DeliveryPartnerProfile.is_available.is_(True)) | (DeliveryPartnerProfile.id.is_(None)),
        )
        .first()
    )

    qr_secret_token = f"QR-{secrets.token_urlsafe(9).upper()}"
    order = Order(
        order_code=f"SCC-{uuid.uuid4().hex[:6].upper()}",
        user_id=current_user.id,
        restaurant_id=rest.id,
        college_id=pickup.college_id,
        pickup_point_id=pickup.id,
        delivery_partner_id=rider.id if rider else None,
        order_type=payload.order_type,
        status="pending",
        payment_status="pending",
        subtotal=round(subtotal, 2),
        discount_amount=discount_amount,
        tax_amount=tax_amount,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        coupon_code=applied_coupon,
        idempotency_key=payload.idempotency_key,
        qr_token=qr_secret_token,
        estimated_arrival_mins=rest.avg_prep_mins + 10,
        notes=payload.notes,
        created_at=now,
    )
    db.add(order)
    db.flush()

    for li in line_items:
        li.order_id = order.id
        db.add(li)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="pending",
            changed_by_user_id=current_user.id,
            notes="Order created; awaiting payment verification",
            created_at=now,
        )
    )
    create_order_qr_and_delivery(db, order=order, restaurant=rest, pickup=pickup)

    if coupon_obj:
        coupon_obj.times_used += 1
        unlocked = (
            db.query(CouponRedemption)
            .filter(
                CouponRedemption.coupon_id == coupon_obj.id,
                CouponRedemption.user_id == current_user.id,
                CouponRedemption.status == "unlocked",
            )
            .first()
        )
        if unlocked:
            unlocked.status = "used"
            unlocked.order_id = order.id
            unlocked.used_at = now
        else:
            db.add(
                CouponRedemption(
                    coupon_id=coupon_obj.id,
                    user_id=current_user.id,
                    order_id=order.id,
                    redeemed_points=0,
                    status="used",
                    used_at=now,
                )
            )

    # Clear user's persistent cart upon order creation
    cart = db.query(Cart).filter(Cart.user_id == current_user.id).first()
    if cart:
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
        cart.restaurant_id = None

    create_notification(
        db,
        user_id=current_user.id,
        title="Order Placed",
        message=f"Order {order.order_code} created (₹{order.total_amount}). Complete payment to confirm.",
        category="order",
        link="/orders",
    )
    if rest.owner_id:
        create_notification(
            db,
            user_id=rest.owner_id,
            title=f"New Order {order.order_code}",
            message=f"New {order.order_type} order worth ₹{order.total_amount} received.",
            category="order",
            link="/partner",
        )
    if rider:
        create_notification(
            db,
            user_id=rider.id,
            title=f"Delivery Assigned: {order.order_code}",
            message=f"Pickup at {rest.name} -> Drop at {pickup.name}.",
            category="delivery",
            link="/delivery",
        )

    _award_order_loyalty(db, current_user, total_amount, order.id)
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)


@router.get("/my", response_model=list[OrderOut])
def list_my_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return current user's order history and active deliveries."""
    orders = (
        db.query(Order)
        .filter(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .limit(30)
        .all()
    )
    return [serialize_order(o, db) for o in orders]


@router.get("/{order_id}", response_model=OrderOut)
def get_order_detail(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return a single order after strict ownership / partner / admin verification."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    allowed = order.user_id == current_user.id or current_user.role == "admin"
    if current_user.role == "restaurant":
        rest = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
        allowed = bool(rest and rest.owner_id == current_user.id)
    elif current_user.role == "delivery":
        allowed = order.delivery_partner_id == current_user.id

    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized to view this order")
    return serialize_order(order, db)


@router.get("/{order_id}/invoice")
def get_order_invoice(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return itemized tax invoice / receipt for an order (ownership enforced)."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access this invoice")

    rest = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
    college = db.query(College).filter(College.id == order.college_id).first()
    pp = db.query(PickupPoint).filter(PickupPoint.id == order.pickup_point_id).first()
    buyer = db.query(User).filter(User.id == order.user_id).first()

    return {
        "invoice_number": f"INV-{order.order_code}",
        "issued_at": order.created_at,
        "order_code": order.order_code,
        "order_type": order.order_type,
        "status": order.status,
        "payment_status": order.payment_status,
        "customer": {
            "name": buyer.name if buyer else current_user.name,
            "email": buyer.email if buyer else current_user.email,
            "college": college.name if college else None,
            "pickup_point": pp.name if pp else None,
        },
        "restaurant": {
            "name": rest.name if rest else None,
            "address": rest.address if rest else None,
            "fssai_license": rest.fssai_license if rest else None,
            "gst_number": rest.gst_number if rest else None,
        },
        "items": [
            {
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "total_price": it.total_price,
            }
            for it in order.items
        ],
        "summary": {
            "subtotal": order.subtotal,
            "discount_amount": order.discount_amount,
            "coupon_code": order.coupon_code,
            "tax_amount": order.tax_amount,
            "delivery_fee": order.delivery_fee,
            "total_amount": order.total_amount,
        },
    }


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    payload: OrderCancelRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel an eligible order, restore stock atomically, and initiate refund if paid."""
    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to cancel this order")
    if order.status not in ("pending", "placed", "confirmed", "accepted"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel order once status is '{order.status}'",
        )

    now = datetime.now(timezone.utc)
    reason = payload.reason if payload else "Cancelled by student"
    prev_status = order.status

    # Restore stock atomically
    for item in order.items:
        if item.surplus_item_id:
            si = (
                db.query(SurplusItem)
                .filter(SurplusItem.id == item.surplus_item_id)
                .with_for_update()
                .first()
            )
            if si:
                si.quantity_available += item.quantity
                if si.expires_at > now and si.safety_status == "approved":
                    si.is_active = True
        elif item.menu_item_id:
            inv = (
                db.query(FoodInventory)
                .filter(FoodInventory.menu_item_id == item.menu_item_id)
                .with_for_update()
                .first()
            )
            if inv:
                inv.available_quantity += item.quantity
            mi = db.query(MenuItem).filter(MenuItem.id == item.menu_item_id).first()
            if mi:
                mi.stock_quantity += item.quantity

    order.cancellation_reason = reason
    order.cancelled_at = now
    if order.payment_status == "paid":
        refund = create_refund_for_order(
            db, order=order, reason=reason, processed_by_user_id=current_user.id
        )
        order.status = "refunded" if (refund and refund.status == "processed") else "refund_pending"
    else:
        order.status = "cancelled"

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status=order.status,
            changed_by_user_id=current_user.id,
            notes=reason,
            created_at=now,
        )
    )
    log_audit(
        db,
        user_id=current_user.id,
        action="order_cancelled",
        resource_type="order",
        resource_id=order.id,
        details=f"Order {order.order_code} cancelled: {reason}",
    )
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)


@router.post("/verify-qr")
def verify_qr_pickup(
    qr_token: str | None = Query(default=None),
    payload: QrVerifyRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify unpredictable QR token with replay protection, expiry, and partner ownership checks."""
    raw_token = (payload.qr_token if payload else None) or qr_token
    if not raw_token:
        raise HTTPException(status_code=400, detail="qr_token is required")
    cleaned_token = raw_token.strip()

    if current_user.role not in ("delivery", "restaurant", "admin"):
        raise HTTPException(
            status_code=403, detail="Only delivery partners, restaurant partners, or admins can verify QR"
        )

    order = db.query(Order).filter(Order.qr_token == cleaned_token).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Invalid QR pickup token")

    # Ownership authorization check
    if current_user.role == "delivery":
        if order.delivery_partner_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="This order is not assigned to you",
            )
    elif current_user.role == "restaurant":
        rest = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
        if not rest or rest.owner_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="This order does not belong to your restaurant",
            )

    if order.status in ("cancelled", "refund_pending", "refunded"):
        raise HTTPException(status_code=400, detail=f"Cannot verify QR for '{order.status}' order")

    now = datetime.now(timezone.utc)
    if order.qr_verified or order.qr_used_at is not None:
        raise HTTPException(status_code=400, detail="QR token has already been used (replay blocked)")

    if order.qr_expires_at and order.qr_expires_at <= now:
        raise HTTPException(status_code=400, detail="QR token has expired")

    qr_record = db.query(QrToken).filter(QrToken.order_id == order.id).with_for_update().first()
    if qr_record:
        if qr_record.status != "active":
            raise HTTPException(status_code=400, detail=f"QR token is '{qr_record.status}'")
        if qr_record.expires_at <= now:
            qr_record.status = "expired"
            db.commit()
            raise HTTPException(status_code=400, detail="QR token has expired")
        qr_record.status = "used"
        qr_record.used_at = now
        qr_record.verified_by_user_id = current_user.id

    prev_status = order.status
    order.qr_verified = True
    order.qr_used_at = now

    if current_user.role == "restaurant" and order.status in ("confirmed", "accepted", "preparing", "ready_for_pickup", "assigned_to_delivery"):
        order.status = "picked_up"
    else:
        order.status = "delivered"
        order.delivered_at = now

    assignment = db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == order.id).first()
    if assignment:
        if order.status == "picked_up":
            assignment.status = "picked_up"
            assignment.picked_up_at = now
        elif order.status == "delivered":
            assignment.status = "delivered"
            assignment.delivered_at = now
            if assignment.delivery_partner_id:
                dp = (
                    db.query(DeliveryPartnerProfile)
                    .filter(DeliveryPartnerProfile.user_id == assignment.delivery_partner_id)
                    .first()
                )
                if dp:
                    dp.total_deliveries += 1
                    dp.total_earnings = round(dp.total_earnings + assignment.rider_earning, 2)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status=order.status,
            changed_by_user_id=current_user.id,
            notes=f"QR verified by {current_user.role} ({current_user.name})",
            created_at=now,
        )
    )
    create_notification(
        db,
        user_id=order.user_id,
        title=f"Order {order.order_code} {order.status.replace('_', ' ').title()}",
        message=f"QR pickup verification completed for {order.order_code}.",
        category="order",
        link="/orders",
    )
    log_audit(
        db,
        user_id=current_user.id,
        action="qr_verified",
        resource_type="order",
        resource_id=order.id,
        details=f"QR verified for {order.order_code} -> {order.status}",
    )
    db.commit()
    return {
        "order_code": order.order_code,
        "status": order.status,
        "qr_verified": True,
        "verified_at": now,
        "message": f"Order {order.order_code} verified via QR ({order.status})!",
    }
