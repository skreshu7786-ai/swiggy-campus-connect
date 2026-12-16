"""Smart Group Ordering: invite links/codes, shared cart, taxes, split payments, and checkout."""

from datetime import datetime, timedelta, timezone
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    DeliveryPartnerProfile,
    FoodInventory,
    GroupOrder,
    GroupOrderCartItem,
    GroupOrderMember,
    MenuItem,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
    PickupPoint,
    Restaurant,
    SystemSetting,
    User,
)
from app.routers.orders import _award_order_loyalty, _get_tax_rate, create_order_qr_and_delivery, serialize_order
from app.schemas import (
    AddGroupCartItemRequest,
    CreateGroupOrderRequest,
    GroupCartItemOut,
    GroupMemberOut,
    GroupOrderOut,
    JoinGroupOrderRequest,
    OrderOut,
    UpdateGroupCartItemRequest,
)
from app.services.ai_group_discount import calculate_group_discount, compute_member_splits_with_tax
from app.services.payments import create_gateway_order, compute_razorpay_signature, finalize_captured_payment
from app.services.security import create_notification, log_audit

router = APIRouter(prefix="/api/group-orders", tags=["Smart Group Ordering"])


def _get_group_discount_config(db: Session) -> dict:
    row = db.query(SystemSetting).filter(SystemSetting.key == "group_max_discount_percent").first()
    try:
        max_cap = float(row.value) if row else 17.0
    except ValueError:
        max_cap = 17.0
    return {"max_cap": max_cap}


def _recompute_and_serialize(grp: GroupOrder, db: Session) -> GroupOrderOut:
    rest = db.query(Restaurant).filter(Restaurant.id == grp.restaurant_id).first()
    pp = db.query(PickupPoint).filter(PickupPoint.id == grp.pickup_point_id).first()

    members = db.query(GroupOrderMember).filter(GroupOrderMember.group_order_id == grp.id).all()
    cart_items = (
        db.query(GroupOrderCartItem).filter(GroupOrderCartItem.group_order_id == grp.id).all()
    )

    member_subtotals: dict[int, float] = {m.user_id: 0.0 for m in members}
    for ci in cart_items:
        member_subtotals[ci.user_id] = member_subtotals.get(ci.user_id, 0.0) + (
            ci.unit_price * ci.quantity
        )

    gross_subtotal = round(sum(member_subtotals.values()), 2)
    cfg = _get_group_discount_config(db)
    discount_info = calculate_group_discount(
        member_count=len(members),
        subtotal=gross_subtotal,
        participates_group_discount=rest.participates_group_discount if rest else True,
        max_discount_cap=cfg["max_cap"],
    )
    delivery_fee = (rest.delivery_fee if rest else 15.0) if gross_subtotal > 0 else 0.0
    tax_rate = _get_tax_rate(db)
    discount_amount, tax_amount, grand_total, splits = compute_member_splits_with_tax(
        member_subtotals=member_subtotals,
        discount_percent=discount_info["discount_percent"],
        delivery_fee=delivery_fee,
        tax_rate=tax_rate,
    )

    grp.discount_percent = discount_info["discount_percent"]
    grp.tax_amount = tax_amount
    grp.total_amount = grand_total
    for m in members:
        m.share_amount = splits.get(m.user_id, 0.0)

    db.commit()

    user_ids = list({m.user_id for m in members} | {ci.user_id for ci in cart_items}) or [-1]
    users_map = {u.id: u.name for u in db.query(User).filter(User.id.in_(user_ids)).all()}
    item_ids = list({ci.menu_item_id for ci in cart_items}) or [-1]
    items_map = {mi.id: mi.name for mi in db.query(MenuItem).filter(MenuItem.id.in_(item_ids)).all()}

    return GroupOrderOut(
        id=grp.id,
        invite_code=grp.invite_code,
        title=grp.title,
        host_user_id=grp.host_user_id,
        restaurant_id=grp.restaurant_id,
        restaurant_name=rest.name if rest else "Partner Restaurant",
        college_id=grp.college_id,
        pickup_point_id=grp.pickup_point_id,
        pickup_point_name=pp.name if pp else "Campus Gate",
        status=grp.status,
        discount_percent=discount_info["discount_percent"],
        discount_reason=discount_info["reason"],
        next_tier_hint=discount_info["next_tier_hint"],
        subtotal=gross_subtotal,
        tax_amount=tax_amount,
        delivery_fee=delivery_fee,
        discount_amount=discount_amount,
        total_amount=grand_total,
        created_at=grp.created_at,
        expires_at=grp.expires_at,
        members=[
            GroupMemberOut(
                id=m.id,
                user_id=m.user_id,
                user_name=users_map.get(m.user_id, f"Student {m.user_id}"),
                subtotal=round(member_subtotals.get(m.user_id, 0.0), 2),
                share_amount=m.share_amount,
                payment_status=m.payment_status,
                payment_reference=m.payment_reference,
            )
            for m in members
        ],
        cart_items=[
            GroupCartItemOut(
                id=ci.id,
                user_id=ci.user_id,
                user_name=users_map.get(ci.user_id, f"Student {ci.user_id}"),
                menu_item_id=ci.menu_item_id,
                item_name=items_map.get(ci.menu_item_id, f"Item {ci.menu_item_id}"),
                quantity=ci.quantity,
                unit_price=ci.unit_price,
                line_total=round(ci.unit_price * ci.quantity, 2),
                notes=ci.notes,
            )
            for ci in cart_items
        ],
    )


def _ensure_group_modifiable(grp: GroupOrder) -> None:
    now = datetime.now(timezone.utc)
    if grp.expires_at <= now:
        raise HTTPException(status_code=400, detail="Group order deadline has expired")
    if grp.status != "open":
        raise HTTPException(status_code=400, detail=f"Group order is '{grp.status}' and locked")


@router.get("", response_model=list[GroupOrderOut])
def list_open_group_orders(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List open, non-expired campus group orders students can join."""
    now = datetime.now(timezone.utc)
    query = db.query(GroupOrder).filter(
        GroupOrder.status.in_(["open", "closed"]),
        GroupOrder.expires_at > now,
    )
    if college_id:
        query = query.filter(GroupOrder.college_id == college_id)
    groups = query.order_by(GroupOrder.created_at.desc()).limit(20).all()
    return [_recompute_and_serialize(g, db) for g in groups]


@router.post("", response_model=GroupOrderOut, status_code=status.HTTP_201_CREATED)
def create_group_order(
    payload: CreateGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new group order and generate a unique invite code."""
    rest = (
        db.query(Restaurant)
        .filter(
            Restaurant.id == payload.restaurant_id,
            Restaurant.is_deleted.is_(False),
            Restaurant.approval_status == "approved",
        )
        .first()
    )
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found or not approved")
    if not rest.is_open:
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")

    pp = (
        db.query(PickupPoint)
        .filter(PickupPoint.id == payload.pickup_point_id, PickupPoint.is_active.is_(True))
        .first()
    )
    if not pp or pp.college_id != rest.college_id:
        raise HTTPException(status_code=400, detail="Invalid pickup point for this restaurant's campus")

    invite_code = f"GRP{secrets.token_hex(3).upper()}"
    grp = GroupOrder(
        invite_code=invite_code,
        title=payload.title.strip(),
        host_user_id=current_user.id,
        restaurant_id=rest.id,
        college_id=pp.college_id,
        pickup_point_id=pp.id,
        status="open",
        notes=payload.notes,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours),
    )
    db.add(grp)
    db.flush()
    db.add(
        GroupOrderMember(
            group_order_id=grp.id,
            user_id=current_user.id,
            share_amount=0.0,
            payment_status="pending",
        )
    )
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.post("/join", response_model=GroupOrderOut)
def join_group_order(
    payload: JoinGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Join a friend's group order via invite code."""
    grp = (
        db.query(GroupOrder)
        .filter(GroupOrder.invite_code == payload.invite_code.strip().upper())
        .first()
    )
    if not grp:
        raise HTTPException(status_code=404, detail="Group order code not found")
    _ensure_group_modifiable(grp)

    existing = (
        db.query(GroupOrderMember)
        .filter(
            GroupOrderMember.group_order_id == grp.id,
            GroupOrderMember.user_id == current_user.id,
        )
        .first()
    )
    if not existing:
        count = (
            db.query(GroupOrderMember)
            .filter(GroupOrderMember.group_order_id == grp.id)
            .count()
        )
        if count >= grp.max_members:
            raise HTTPException(status_code=400, detail="Group order has reached maximum participant limit")
        db.add(
            GroupOrderMember(
                group_order_id=grp.id,
                user_id=current_user.id,
                share_amount=0.0,
                payment_status="pending",
            )
        )
        create_notification(
            db,
            user_id=grp.host_user_id,
            title="Friend Joined Group Order",
            message=f"{current_user.name} joined '{grp.title}' ({grp.invite_code}).",
            category="group_order",
            link="/group-order",
        )
        db.commit()
    return _recompute_and_serialize(grp, db)


@router.get("/{group_id}", response_model=GroupOrderOut)
def get_group_order(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch group order details with membership or same-campus authorization."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")

    is_member = (
        db.query(GroupOrderMember)
        .filter(
            GroupOrderMember.group_order_id == grp.id,
            GroupOrderMember.user_id == current_user.id,
        )
        .first()
        is not None
    )
    if not is_member and current_user.role != "admin" and current_user.college_id != grp.college_id:
        raise HTTPException(status_code=403, detail="Not authorized to view this group order")

    return _recompute_and_serialize(grp, db)


@router.post("/{group_id}/leave", response_model=GroupOrderOut)
def leave_group_order(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow a participant (non-host) to leave an open group order and remove their items."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    _ensure_group_modifiable(grp)
    if grp.host_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Host cannot leave; close or cancel the group instead")

    member = (
        db.query(GroupOrderMember)
        .filter(
            GroupOrderMember.group_order_id == grp.id,
            GroupOrderMember.user_id == current_user.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="You are not a participant in this group")
    if member.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Cannot leave after your split payment is captured")

    db.query(GroupOrderCartItem).filter(
        GroupOrderCartItem.group_order_id == grp.id,
        GroupOrderCartItem.user_id == current_user.id,
    ).delete()
    db.delete(member)
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.post("/{group_id}/items", response_model=GroupOrderOut)
def add_item_to_group_cart(
    group_id: int,
    payload: AddGroupCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a dish from the group's restaurant to the shared cart (membership required)."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    _ensure_group_modifiable(grp)

    member = (
        db.query(GroupOrderMember)
        .filter(
            GroupOrderMember.group_order_id == grp.id,
            GroupOrderMember.user_id == current_user.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=403,
            detail="You must join this group order with its invite code before adding items",
        )

    mi = (
        db.query(MenuItem)
        .filter(
            MenuItem.id == payload.menu_item_id,
            MenuItem.restaurant_id == grp.restaurant_id,
            MenuItem.is_available.is_(True),
            MenuItem.is_deleted.is_(False),
        )
        .first()
    )
    if not mi:
        raise HTTPException(
            status_code=400, detail="Menu item not available at this group's restaurant"
        )

    existing_ci = (
        db.query(GroupOrderCartItem)
        .filter(
            GroupOrderCartItem.group_order_id == grp.id,
            GroupOrderCartItem.user_id == current_user.id,
            GroupOrderCartItem.menu_item_id == mi.id,
        )
        .first()
    )
    if existing_ci:
        existing_ci.quantity = min(existing_ci.quantity + payload.quantity, 10)
        if payload.notes:
            existing_ci.notes = payload.notes
    else:
        db.add(
            GroupOrderCartItem(
                group_order_id=grp.id,
                user_id=current_user.id,
                menu_item_id=mi.id,
                quantity=payload.quantity,
                unit_price=mi.price,
                notes=payload.notes,
            )
        )
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.patch("/{group_id}/items/{cart_item_id}", response_model=GroupOrderOut)
def update_group_cart_item(
    group_id: int,
    cart_item_id: int,
    payload: UpdateGroupCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow participant to edit quantity or notes of their own group cart item."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    _ensure_group_modifiable(grp)

    ci = (
        db.query(GroupOrderCartItem)
        .filter(GroupOrderCartItem.id == cart_item_id, GroupOrderCartItem.group_order_id == grp.id)
        .first()
    )
    if not ci:
        raise HTTPException(status_code=404, detail="Cart item not found")
    if ci.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only edit your own items")

    ci.quantity = payload.quantity
    if payload.notes is not None:
        ci.notes = payload.notes
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.delete("/{group_id}/items/{cart_item_id}", response_model=GroupOrderOut)
def remove_group_cart_item(
    group_id: int,
    cart_item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove an item from the shared group cart."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    _ensure_group_modifiable(grp)
    ci = (
        db.query(GroupOrderCartItem)
        .filter(GroupOrderCartItem.id == cart_item_id, GroupOrderCartItem.group_order_id == grp.id)
        .first()
    )
    if not ci:
        raise HTTPException(status_code=404, detail="Cart item not found")
    if ci.user_id != current_user.id and grp.host_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the item owner or host can remove it")

    db.delete(ci)
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.post("/{group_id}/close", response_model=GroupOrderOut)
def close_group_order(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Host locks the group cart before final checkout."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).with_for_update().first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    if grp.host_user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the group host can close the group order")
    if grp.status != "open":
        raise HTTPException(status_code=400, detail=f"Group order is already '{grp.status}'")
    grp.status = "closed"
    grp.closed_at = datetime.now(timezone.utc)
    db.commit()
    return _recompute_and_serialize(grp, db)


@router.post("/{group_id}/pay-share", response_model=GroupOrderOut)
def pay_my_group_share(
    group_id: int,
    gateway_payment_id: str | None = Query(default=None),
    gateway_order_id: str | None = Query(default=None),
    gateway_signature: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify payment for participant's split share (never marks paid without verified payment)."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    if grp.status not in ("open", "closed"):
        raise HTTPException(status_code=400, detail="Group order is already completed or cancelled")

    summary = _recompute_and_serialize(grp, db)
    member = (
        db.query(GroupOrderMember)
        .filter(
            GroupOrderMember.group_order_id == grp.id,
            GroupOrderMember.user_id == current_user.id,
        )
        .with_for_update()
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="You are not a participant in this group")
    if member.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Your split share is already paid")
    if member.share_amount <= 0:
        raise HTTPException(status_code=400, detail="Add an item to your cart before paying your share")

    # Require verified Payment record; if client passed gateway verification details, verify them
    if gateway_order_id and gateway_payment_id and gateway_signature:
        from app.services.payments import verify_razorpay_signature

        payment = (
            db.query(Payment)
            .filter(
                Payment.gateway_order_id == gateway_order_id,
                Payment.group_order_id == grp.id,
                Payment.user_id == current_user.id,
            )
            .with_for_update()
            .first()
        )
        if not payment:
            raise HTTPException(status_code=404, detail="Payment order not found")
        if not verify_razorpay_signature(gateway_order_id, gateway_payment_id, gateway_signature):
            raise HTTPException(status_code=400, detail="Invalid payment signature")
        payment.gateway_payment_id = gateway_payment_id
        payment.gateway_signature = gateway_signature
        payment.status = "captured"
        finalize_captured_payment(db, payment, actor_user_id=current_user.id)
        db.commit()
        return _recompute_and_serialize(grp, db)

    # Check if an already-captured Payment exists for this user & group
    captured = (
        db.query(Payment)
        .filter(
            Payment.group_order_id == grp.id,
            Payment.user_id == current_user.id,
            Payment.status == "captured",
        )
        .first()
    )
    if not captured:
        raise HTTPException(
            status_code=402,
            detail="Payment verification required. Use /api/payments/create-order & /api/payments/verify first.",
        )
    finalize_captured_payment(db, captured, actor_user_id=current_user.id)
    db.commit()
    return summary


@router.post("/{group_id}/checkout", response_model=OrderOut)
def checkout_group_order(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Convert the shared group cart into a consolidated campus order inside a locked DB transaction."""
    grp = db.query(GroupOrder).filter(GroupOrder.id == group_id).with_for_update().first()
    if not grp:
        raise HTTPException(status_code=404, detail="Group order not found")
    if grp.host_user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the group host can place the final order")
    if grp.status not in ("open", "closed"):
        raise HTTPException(status_code=400, detail="Group order already checked out or cancelled")

    now = datetime.now(timezone.utc)
    if grp.expires_at <= now:
        raise HTTPException(status_code=400, detail="Group order has expired")

    # Prevent duplicate checkout if order already exists for this group
    existing_order = db.query(Order).filter(Order.group_order_id == grp.id).first()
    if existing_order:
        raise HTTPException(status_code=400, detail="Group order has already been checked out")

    summary = _recompute_and_serialize(grp, db)
    if not summary.cart_items:
        raise HTTPException(status_code=400, detail="Add at least one item before checking out")

    rest = db.query(Restaurant).filter(Restaurant.id == grp.restaurant_id).first()
    pp = db.query(PickupPoint).filter(PickupPoint.id == grp.pickup_point_id).first()
    if not rest or not rest.is_open or rest.approval_status != "approved":
        raise HTTPException(status_code=400, detail="Restaurant is closed or unavailable")

    rider = (
        db.query(User)
        .outerjoin(DeliveryPartnerProfile, DeliveryPartnerProfile.user_id == User.id)
        .filter(
            User.role == "delivery",
            User.is_active.is_(True),
            User.is_deleted.is_(False),
            (DeliveryPartnerProfile.approval_status == "approved") | (DeliveryPartnerProfile.id.is_(None)),
        )
        .first()
    )

    all_paid = all(m.payment_status == "paid" for m in summary.members if m.share_amount > 0)
    qr_token = f"QR-{secrets.token_urlsafe(9).upper()}"

    order = Order(
        order_code=f"GRP-{uuid.uuid4().hex[:5].upper()}",
        user_id=grp.host_user_id,
        restaurant_id=grp.restaurant_id,
        college_id=grp.college_id,
        pickup_point_id=grp.pickup_point_id,
        delivery_partner_id=rider.id if rider else None,
        group_order_id=grp.id,
        order_type="group",
        status="confirmed" if all_paid else "pending",
        payment_status="paid" if all_paid else "pending",
        subtotal=summary.subtotal,
        discount_amount=summary.discount_amount,
        tax_amount=summary.tax_amount,
        delivery_fee=summary.delivery_fee,
        total_amount=summary.total_amount,
        coupon_code=f"GROUP{int(summary.discount_percent)}",
        qr_token=qr_token,
        estimated_arrival_mins=(rest.avg_prep_mins if rest else 20) + 12,
        notes=f"Group Order '{grp.title}' ({len(summary.members)} students)",
        created_at=now,
    )
    db.add(order)
    db.flush()

    for ci in summary.cart_items:
        mi = db.query(MenuItem).filter(MenuItem.id == ci.menu_item_id).with_for_update().first()
        if mi:
            inv = db.query(FoodInventory).filter(FoodInventory.menu_item_id == mi.id).with_for_update().first()
            if inv and inv.available_quantity >= ci.quantity:
                inv.available_quantity -= ci.quantity
                mi.stock_quantity = inv.available_quantity
            mi.order_count += ci.quantity
        db.add(
            OrderItem(
                order_id=order.id,
                menu_item_id=ci.menu_item_id,
                item_name=ci.item_name,
                quantity=ci.quantity,
                unit_price=ci.unit_price,
                total_price=ci.line_total,
                ordered_by_user_id=ci.user_id,
            )
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status=order.status,
            changed_by_user_id=current_user.id,
            notes=f"Group order checked out ({len(summary.members)} members)",
            created_at=now,
        )
    )
    if pp:
        create_order_qr_and_delivery(db, order=order, restaurant=rest, pickup=pp)

    grp.status = "ordered"
    grp.closed_at = grp.closed_at or now
    _award_order_loyalty(db, current_user, summary.total_amount, order.id)

    for m in summary.members:
        create_notification(
            db,
            user_id=m.user_id,
            title=f"Group Order {order.order_code} Submitted!",
            message=f"Your group order '{grp.title}' has been submitted to {rest.name}.",
            category="group_order",
            link="/orders",
        )

    log_audit(
        db,
        user_id=current_user.id,
        action="group_order_checked_out",
        resource_type="group_order",
        resource_id=grp.id,
        details=f"Created consolidated order {order.order_code} (₹{order.total_amount})",
    )
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)
