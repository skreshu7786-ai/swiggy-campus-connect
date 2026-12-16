"""Role-based Dashboards: Restaurant Partner, Delivery Partner, and Platform Admin."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_role
from app.database import get_db
from app.models import (
    AuditLog,
    College,
    CommunityPost,
    Complaint,
    ContentReport,
    Coupon,
    DeliveryAssignment,
    DeliveryPartnerProfile,
    FoodImage,
    FoodInventory,
    GroupOrder,
    MenuItem,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
    PickupPoint,
    Restaurant,
    RestaurantVerification,
    Review,
    SurplusItem,
    SystemSetting,
    User,
)
from app.routers.orders import ALLOWED_TRANSITIONS, VALID_ORDER_STATUSES, serialize_order
from app.schemas import (
    CollegeCreate,
    ComplaintCreate,
    ComplaintResolveRequest,
    CouponCreate,
    MenuItemCreate,
    MenuItemUpdate,
    PartnerApprovalRequest,
    RestaurantProfileUpdate,
    SurplusItemCreate,
    SurplusSafetyReviewRequest,
    SystemSettingUpdate,
)
from app.services.ai_demand_forecast import predict_campus_demand
from app.services.payments import create_refund_for_order
from app.services.security import (
    ALLOWED_IMAGE_EXTS,
    ALLOWED_IMAGE_MIMES,
    create_notification,
    log_audit,
    save_validated_upload,
)

router = APIRouter(prefix="/api/dashboards", tags=["Role Dashboards"])


# ========================
# RESTAURANT PARTNER ROUTES
# ========================


def _get_partner_restaurant(
    user: User, db: Session, restaurant_id: int | None = None
) -> Restaurant:
    """Strictly resolve a restaurant owned by `user` (or any specific restaurant for admin)."""
    if user.role == "admin":
        q = db.query(Restaurant).filter(Restaurant.is_deleted.is_(False))
        rest = q.filter(Restaurant.id == restaurant_id).first() if restaurant_id else q.first()
        if not rest:
            raise HTTPException(status_code=404, detail="Restaurant not found")
        return rest

    rest = (
        db.query(Restaurant)
        .filter(Restaurant.owner_id == user.id, Restaurant.is_deleted.is_(False))
        .first()
    )
    if not rest:
        raise HTTPException(
            status_code=404, detail="No restaurant profile linked to your partner account"
        )
    return rest


@router.get("/restaurant/overview")
def restaurant_dashboard_overview(
    restaurant_id: int | None = Query(default=None),
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Return partner restaurant menu, incoming orders, daily/monthly revenue, reviews & AI forecast."""
    rest = _get_partner_restaurant(current_user, db, restaurant_id)
    orders = (
        db.query(Order)
        .filter(Order.restaurant_id == rest.id)
        .order_by(Order.created_at.desc())
        .limit(80)
        .all()
    )
    active_orders = [o for o in orders if o.status not in ("cancelled", "refunded")]
    delivered_orders = [o for o in orders if o.status == "delivered"]
    cancelled_orders = [o for o in orders if o.status in ("cancelled", "refunded")]
    total_revenue = round(sum(o.total_amount for o in active_orders), 2)
    avg_order_value = round(total_revenue / max(len(active_orders), 1), 2)
    group_orders_count = sum(1 for o in active_orders if o.order_type == "group")

    menu = (
        db.query(MenuItem)
        .filter(MenuItem.restaurant_id == rest.id, MenuItem.is_deleted.is_(False))
        .order_by(MenuItem.id)
        .all()
    )
    surplus = (
        db.query(SurplusItem)
        .filter(SurplusItem.restaurant_id == rest.id)
        .order_by(SurplusItem.created_at.desc())
        .all()
    )
    surplus_sales_count = sum(1 for o in active_orders if o.order_type == "surplus")
    reviews = (
        db.query(Review, User)
        .join(User, User.id == Review.user_id)
        .filter(Review.restaurant_id == rest.id, Review.is_deleted.is_(False))
        .order_by(Review.created_at.desc())
        .limit(15)
        .all()
    )
    verifications = (
        db.query(RestaurantVerification)
        .filter(RestaurantVerification.restaurant_id == rest.id)
        .order_by(RestaurantVerification.created_at.desc())
        .all()
    )
    forecast = predict_campus_demand(db=db, restaurant_id=rest.id)

    sales_by_day: dict[str, dict] = {}
    sales_by_month: dict[str, dict] = {}
    for o in reversed(active_orders):
        day_label = o.created_at.strftime("%d %b")
        month_label = o.created_at.strftime("%b %Y")
        d_entry = sales_by_day.setdefault(day_label, {"date": day_label, "revenue": 0.0, "orders": 0})
        d_entry["revenue"] = round(d_entry["revenue"] + o.total_amount, 2)
        d_entry["orders"] += 1

        m_entry = sales_by_month.setdefault(month_label, {"month": month_label, "revenue": 0.0, "orders": 0})
        m_entry["revenue"] = round(m_entry["revenue"] + o.total_amount, 2)
        m_entry["orders"] += 1

    popular_items = sorted(menu, key=lambda m: m.order_count, reverse=True)[:5]

    return {
        "restaurant": rest,
        "kpis": {
            "total_orders": len(active_orders),
            "completed_orders": len(delivered_orders),
            "cancelled_orders": len(cancelled_orders),
            "total_revenue": total_revenue,
            "avg_order_value": avg_order_value,
            "group_orders": group_orders_count,
            "surplus_sales": surplus_sales_count,
            "active_menu_items": sum(1 for m in menu if m.is_available),
            "active_surplus_listings": sum(
                1 for s in surplus if s.is_active and s.quantity_available > 0
            ),
            "rating": rest.rating,
        },
        "menu": menu,
        "popular_items": [
            {"id": m.id, "name": m.name, "order_count": m.order_count, "price": m.price}
            for m in popular_items
        ],
        "surplus": surplus,
        "incoming_orders": [serialize_order(o, db) for o in orders[:20]],
        "sales_series": list(sales_by_day.values())[-14:],
        "monthly_sales_series": list(sales_by_month.values())[-6:],
        "reviews": [
            {
                "id": r.id,
                "user_name": u.name,
                "rating": r.rating,
                "comment": r.comment,
                "recommended_dish": r.recommended_dish,
                "created_at": r.created_at,
            }
            for r, u in reviews
        ],
        "verifications": verifications,
        "demand_forecast": forecast,
    }


@router.patch("/restaurant/profile")
def update_restaurant_profile(
    payload: RestaurantProfileUpdate,
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Update partner restaurant profile details (strictly own restaurant)."""
    rest = _get_partner_restaurant(current_user, db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rest, field, value)
    db.commit()
    db.refresh(rest)
    return rest


@router.post("/restaurant/menu", status_code=201)
def add_menu_item(
    payload: MenuItemCreate,
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Add a new student-friendly dish to the partner restaurant menu."""
    rest = _get_partner_restaurant(current_user, db)
    if rest.approval_status != "approved" and current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Restaurant must be approved by Admin before publishing menu items",
        )
    data = payload.model_dump()
    mi = MenuItem(restaurant_id=rest.id, **data)
    db.add(mi)
    db.flush()
    db.add(
        FoodInventory(
            menu_item_id=mi.id,
            daily_limit=mi.stock_quantity,
            available_quantity=mi.stock_quantity,
        )
    )
    db.commit()
    db.refresh(mi)
    return mi


@router.patch("/restaurant/menu/{item_id}")
def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Update menu item (strictly enforces restaurant ownership)."""
    rest = _get_partner_restaurant(current_user, db)
    mi = (
        db.query(MenuItem)
        .filter(MenuItem.id == item_id, MenuItem.is_deleted.is_(False))
        .first()
    )
    if not mi:
        raise HTTPException(status_code=404, detail="Menu item not found")
    if current_user.role != "admin" and mi.restaurant_id != rest.id:
        raise HTTPException(status_code=403, detail="Not authorized to modify another restaurant's menu")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(mi, field, value)
    if payload.stock_quantity is not None:
        inv = db.query(FoodInventory).filter(FoodInventory.menu_item_id == mi.id).first()
        if inv:
            inv.available_quantity = payload.stock_quantity
    db.commit()
    db.refresh(mi)
    return mi


@router.delete("/restaurant/menu/{item_id}")
def delete_menu_item(
    item_id: int,
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Soft-delete a menu item (strictly enforces restaurant ownership)."""
    rest = _get_partner_restaurant(current_user, db)
    mi = (
        db.query(MenuItem)
        .filter(MenuItem.id == item_id, MenuItem.is_deleted.is_(False))
        .first()
    )
    if not mi:
        raise HTTPException(status_code=404, detail="Menu item not found")
    if current_user.role != "admin" and mi.restaurant_id != rest.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete another restaurant's item")
    mi.is_deleted = True
    mi.is_available = False
    db.commit()
    return {"message": "Menu item removed", "id": mi.id}


@router.post("/restaurant/menu/{item_id}/image")
async def upload_menu_item_image(
    item_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """Upload validated image for a menu item owned by the partner restaurant."""
    rest = _get_partner_restaurant(current_user, db)
    mi = (
        db.query(MenuItem)
        .filter(MenuItem.id == item_id, MenuItem.is_deleted.is_(False))
        .first()
    )
    if not mi:
        raise HTTPException(status_code=404, detail="Menu item not found")
    if current_user.role != "admin" and mi.restaurant_id != rest.id:
        raise HTTPException(status_code=403, detail="Not authorized to upload image for another restaurant")

    rel_url, _, mime = await save_validated_upload(
        file,
        subdir="menu_images",
        allowed_exts=ALLOWED_IMAGE_EXTS,
        allowed_mimes=ALLOWED_IMAGE_MIMES,
    )
    mi.image_url = rel_url
    db.add(
        FoodImage(
            menu_item_id=mi.id,
            restaurant_id=rest.id,
            file_path=rel_url,
            mime_type=mime,
            is_primary=True,
        )
    )
    db.commit()
    return {"menu_item_id": mi.id, "image_url": rel_url}


@router.post("/restaurant/surplus", status_code=201)
def create_surplus_listing(
    payload: SurplusItemCreate,
    current_user: User = Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db),
):
    """List surplus meals (created as pending_inspection; NEVER auto-approved for food safety)."""
    rest = _get_partner_restaurant(current_user, db)
    if rest.approval_status != "approved" and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Restaurant must be approved first")
    if payload.discounted_price >= payload.original_price:
        raise HTTPException(status_code=400, detail="Discounted price must be lower than original price")

    surplus = SurplusItem(
        restaurant_id=rest.id,
        menu_item_id=payload.menu_item_id,
        title=payload.title.strip(),
        original_price=payload.original_price,
        discounted_price=payload.discounted_price,
        quantity_available=payload.quantity_available,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.hours_until_expiry),
        safety_checked=False,  # Never automatically mark food safety inspection completed
        safety_status="pending_inspection",
        safety_notes=payload.safety_notes.strip(),
        is_active=True,
    )
    db.add(surplus)
    db.flush()

    admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
    for admin in admins:
        create_notification(
            db,
            user_id=admin.id,
            title="Surplus Food Safety Check Needed",
            message=f"{rest.name} listed '{surplus.title}' ({surplus.quantity_available} qty) awaiting safety approval.",
            category="surplus_safety",
            link="/admin",
        )

    db.commit()
    db.refresh(surplus)
    return surplus


@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    status: str,
    notes: str | None = Query(default=None),
    current_user: User = Depends(require_role("restaurant", "delivery", "admin")),
    db: Session = Depends(get_db),
):
    """Advance order lifecycle with strict status transition, ownership, and role checks."""
    if status not in VALID_ORDER_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid order status")

    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Enforce strict object-level ownership
    if current_user.role == "restaurant":
        rest = _get_partner_restaurant(current_user, db)
        if order.restaurant_id != rest.id:
            raise HTTPException(status_code=403, detail="Not authorized to update another restaurant's order")
        if status in ("picked_up", "delivered") and not order.qr_verified and status == "delivered":
            raise HTTPException(status_code=400, detail="Delivery requires QR verification or rider handoff")
    elif current_user.role == "delivery":
        if order.delivery_partner_id != current_user.id:
            raise HTTPException(status_code=403, detail="This delivery is not assigned to you")
        if status in ("confirmed", "accepted", "preparing", "ready_for_pickup"):
            raise HTTPException(status_code=403, detail="Delivery partners cannot set kitchen statuses")
        if status == "delivered" and not order.qr_verified:
            raise HTTPException(
                status_code=400,
                detail="Verify the student's QR code pass before marking delivery completed",
            )

    prev_status = order.status
    # Allow 'placed' legacy orders to transition seamlessly
    allowed_next = ALLOWED_TRANSITIONS.get(prev_status, set())
    if prev_status == "placed":
        allowed_next = {"confirmed", "accepted", "preparing", "out_for_delivery", "cancelled"}
    if status != prev_status and status not in allowed_next and current_user.role != "admin":
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status transition from '{prev_status}' to '{status}'",
        )

    now = datetime.now(timezone.utc)
    order.status = status
    if status == "cancelled" and order.payment_status == "paid":
        create_refund_for_order(
            db,
            order=order,
            reason=notes or "Cancelled by restaurant/admin",
            processed_by_user_id=current_user.id,
        )

    assignment = db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == order.id).first()
    if assignment:
        if status == "picked_up":
            assignment.status = "picked_up"
            assignment.picked_up_at = now
        elif status == "out_for_delivery":
            assignment.status = "out_for_delivery"
        elif status == "delivered":
            assignment.status = "delivered"
            assignment.delivered_at = now
            order.delivered_at = now

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status=status,
            changed_by_user_id=current_user.id,
            notes=notes or f"Status updated by {current_user.role}",
            created_at=now,
        )
    )
    create_notification(
        db,
        user_id=order.user_id,
        title=f"Order {order.order_code}: {status.replace('_', ' ').title()}",
        message=f"Your order status changed from {prev_status} to {status.replace('_', ' ')}.",
        category="order",
        link="/orders",
    )
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)


# ========================
# DELIVERY PARTNER ROUTES
# ========================


@router.get("/delivery/overview")
def delivery_dashboard_overview(
    current_user: User = Depends(require_role("delivery", "admin")),
    db: Session = Depends(get_db),
):
    """Return ONLY deliveries assigned to this rider plus unassigned eligible campus drops."""
    dp_profile = (
        db.query(DeliveryPartnerProfile)
        .filter(DeliveryPartnerProfile.user_id == current_user.id)
        .first()
    )

    if current_user.role == "admin":
        assigned_orders = (
            db.query(Order)
            .filter(
                Order.status.in_(
                    ["pending", "placed", "confirmed", "accepted", "preparing", "ready_for_pickup", "assigned_to_delivery", "picked_up", "out_for_delivery", "at_pickup_point"]
                )
            )
            .order_by(Order.created_at.desc())
            .all()
        )
        completed_orders = (
            db.query(Order)
            .filter(Order.status == "delivered")
            .order_by(Order.updated_at.desc())
            .limit(20)
            .all()
        )
        available_orders = []
    else:
        assigned_orders = (
            db.query(Order)
            .filter(
                Order.delivery_partner_id == current_user.id,
                Order.status.in_(
                    ["pending", "placed", "confirmed", "accepted", "preparing", "ready_for_pickup", "assigned_to_delivery", "picked_up", "out_for_delivery", "at_pickup_point"]
                ),
            )
            .order_by(Order.created_at.desc())
            .all()
        )
        completed_orders = (
            db.query(Order)
            .filter(Order.delivery_partner_id == current_user.id, Order.status == "delivered")
            .order_by(Order.updated_at.desc())
            .limit(20)
            .all()
        )
        available_orders = (
            db.query(Order)
            .filter(
                Order.delivery_partner_id.is_(None),
                Order.status.in_(["confirmed", "accepted", "preparing", "ready_for_pickup"]),
            )
            .order_by(Order.created_at.desc())
            .limit(10)
            .all()
        )

    assignments = {
        da.order_id: da
        for da in db.query(DeliveryAssignment)
        .filter(
            DeliveryAssignment.order_id.in_([o.id for o in assigned_orders + available_orders] or [-1])
        )
        .all()
    }

    earnings = round(
        sum(
            (db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == o.id).first().rider_earning)
            if db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == o.id).first()
            else 28.0
            for o in completed_orders
        ),
        2,
    )

    def _enrich(o: Order) -> dict:
        base = serialize_order(o, db).model_dump()
        da = assignments.get(o.id)
        base["delivery_details"] = {
            "assignment_status": da.status if da else "assigned",
            "pickup_address": da.pickup_address if da else None,
            "drop_address": da.drop_address if da else None,
            "pickup_lat": da.pickup_lat if da else 12.9902,
            "pickup_lng": da.pickup_lng if da else 80.2310,
            "drop_lat": da.drop_lat if da else 12.9915,
            "drop_lng": da.drop_lng if da else 80.2337,
            "rider_earning": da.rider_earning if da else 28.0,
        }
        return base

    return {
        "rider_name": current_user.name,
        "approval_status": dp_profile.approval_status if dp_profile else ("approved" if current_user.is_verified else "pending"),
        "is_available": dp_profile.is_available if dp_profile else True,
        "vehicle_type": dp_profile.vehicle_type if dp_profile else "bicycle",
        "kpis": {
            "active_deliveries": len(assigned_orders),
            "available_pool": len(available_orders),
            "completed_deliveries": len(completed_orders),
            "estimated_earnings_inr": earnings,
            "on_time_rate": "100%" if len(completed_orders) > 0 else "N/A",
        },
        "active_orders": [_enrich(o) for o in assigned_orders],
        "available_assignments": [_enrich(o) for o in available_orders],
        "recent_history": [serialize_order(o, db) for o in completed_orders[:10]],
    }


@router.post("/delivery/availability")
def toggle_delivery_availability(
    is_available: bool,
    current_user: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    """Toggle online/offline availability for an approved delivery partner."""
    dp = (
        db.query(DeliveryPartnerProfile)
        .filter(DeliveryPartnerProfile.user_id == current_user.id)
        .first()
    )
    if not dp:
        dp = DeliveryPartnerProfile(
            user_id=current_user.id, approval_status="approved" if current_user.is_verified else "pending"
        )
        db.add(dp)
    if dp.approval_status != "approved" and is_available:
        raise HTTPException(status_code=403, detail="Account pending admin approval")
    dp.is_available = is_available
    db.commit()
    return {"is_available": dp.is_available}


@router.post("/delivery/assignments/{order_id}/accept")
def accept_delivery_assignment(
    order_id: int,
    current_user: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    """Accept an unassigned or assigned delivery order."""
    dp = db.query(DeliveryPartnerProfile).filter(DeliveryPartnerProfile.user_id == current_user.id).first()
    if dp and dp.approval_status != "approved":
        raise HTTPException(status_code=403, detail="Delivery partner account is pending approval")

    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.delivery_partner_id is not None and order.delivery_partner_id != current_user.id:
        raise HTTPException(status_code=409, detail="Order already assigned to another delivery partner")

    now = datetime.now(timezone.utc)
    order.delivery_partner_id = current_user.id
    if order.status == "ready_for_pickup":
        order.status = "assigned_to_delivery"
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status="ready_for_pickup",
                to_status="assigned_to_delivery",
                changed_by_user_id=current_user.id,
                notes=f"Accepted by {current_user.name}",
                created_at=now,
            )
        )

    da = db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == order.id).first()
    if da:
        da.delivery_partner_id = current_user.id
        da.status = "accepted"
        da.accepted_at = now
    db.commit()
    return {"order_id": order.id, "status": order.status, "delivery_partner_id": current_user.id}


@router.post("/delivery/assignments/{order_id}/reject")
def reject_delivery_assignment(
    order_id: int,
    current_user: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    """Release an assigned delivery back to the unassigned pool before pickup."""
    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.delivery_partner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Order is not assigned to you")
    if order.status in ("picked_up", "out_for_delivery", "delivered"):
        raise HTTPException(status_code=400, detail="Cannot reject an order already picked up")

    order.delivery_partner_id = None
    da = db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == order.id).first()
    if da:
        da.delivery_partner_id = None
        da.status = "unassigned"
    db.commit()
    return {"order_id": order.id, "message": "Assignment released back to campus pool"}


# ========================
# ADMIN PLATFORM ROUTES
# ========================


@router.get("/admin/overview")
def admin_dashboard_overview(
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Comprehensive platform KPIs, partner approvals, surplus safety queue, moderation & audit logs."""
    total_students = db.query(User).filter(User.role == "student", User.is_deleted.is_(False)).count()
    verified_students = (
        db.query(User)
        .filter(User.role == "student", User.is_verified.is_(True), User.is_deleted.is_(False))
        .count()
    )
    restaurants = db.query(Restaurant).filter(Restaurant.is_deleted.is_(False)).order_by(Restaurant.id.desc()).all()
    delivery_profiles = (
        db.query(DeliveryPartnerProfile, User)
        .join(User, User.id == DeliveryPartnerProfile.user_id)
        .order_by(DeliveryPartnerProfile.created_at.desc())
        .all()
    )
    total_orders = db.query(Order).filter(Order.status.notin_(["cancelled", "refunded"])).count()
    group_orders = db.query(Order).filter(Order.order_type == "group").count()
    surplus_orders = db.query(Order).filter(Order.order_type == "surplus").count()
    total_gmv = (
        db.query(func.coalesce(func.sum(Order.total_amount), 0.0))
        .filter(Order.status.notin_(["cancelled", "refunded"]))
        .scalar()
    )

    colleges = db.query(College).filter(College.is_deleted.is_(False)).all()
    campus_performance = []
    for col in colleges:
        col_orders = (
            db.query(Order)
            .filter(Order.college_id == col.id, Order.status.notin_(["cancelled", "refunded"]))
            .all()
        )
        col_students = (
            db.query(User)
            .filter(User.college_id == col.id, User.role == "student", User.is_deleted.is_(False))
            .count()
        )
        campus_performance.append(
            {
                "college": col.short_name,
                "students": col_students,
                "orders": len(col_orders),
                "revenue": round(sum(o.total_amount for o in col_orders), 2),
            }
        )

    students = (
        db.query(User)
        .filter(User.role == "student", User.is_deleted.is_(False))
        .order_by(User.created_at.desc())
        .all()
    )
    complaints = db.query(Complaint).order_by(Complaint.created_at.desc()).all()
    coupons = db.query(Coupon).order_by(Coupon.id.desc()).all()
    pending_surplus = (
        db.query(SurplusItem, Restaurant)
        .join(Restaurant, Restaurant.id == SurplusItem.restaurant_id)
        .order_by(SurplusItem.created_at.desc())
        .limit(25)
        .all()
    )
    reports = (
        db.query(ContentReport)
        .order_by(ContentReport.created_at.desc())
        .limit(20)
        .all()
    )
    recent_orders = db.query(Order).order_by(Order.created_at.desc()).limit(25).all()
    recent_payments = db.query(Payment).order_by(Payment.created_at.desc()).limit(25).all()
    audit_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(40).all()
    suspicious_logs = (
        db.query(AuditLog)
        .filter(AuditLog.severity.in_(["warning", "critical"]))
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    settings_rows = db.query(SystemSetting).order_by(SystemSetting.key).all()
    forecast = predict_campus_demand(db=db)

    return {
        "kpis": {
            "total_students": total_students,
            "verified_students": verified_students,
            "total_colleges": len(colleges),
            "total_restaurants": len(restaurants),
            "active_restaurants": sum(1 for r in restaurants if r.approval_status == "approved"),
            "approved_delivery_partners": sum(
                1 for dp, _ in delivery_profiles if dp.approval_status == "approved"
            ),
            "total_orders": total_orders,
            "group_order_adoption_pct": round((group_orders / max(total_orders, 1)) * 100, 1),
            "surplus_orders": surplus_orders,
            "open_complaints": sum(1 for c in complaints if c.status != "resolved"),
            "total_gmv_inr": round(float(total_gmv), 2),
            "avg_order_value_inr": round(float(total_gmv) / max(total_orders, 1), 1),
        },
        "campus_performance": campus_performance,
        "students": [
            {
                "id": s.id,
                "name": s.name,
                "email": s.email,
                "college_email": s.college_email,
                "is_verified": s.is_verified,
                "verification_status": s.verification_status,
                "is_active": s.is_active,
                "loyalty_points": s.loyalty_points,
                "loyalty_tier": s.loyalty_tier,
            }
            for s in students
        ],
        "restaurants": [
            {
                "id": r.id,
                "name": r.name,
                "cuisine": r.cuisine,
                "college_id": r.college_id,
                "approval_status": r.approval_status,
                "fssai_license": r.fssai_license,
                "verification_doc_path": r.verification_doc_path,
                "is_open": r.is_open,
                "rating": r.rating,
            }
            for r in restaurants
        ],
        "delivery_partners": [
            {
                "user_id": u.id,
                "name": u.name,
                "email": u.email,
                "vehicle_type": dp.vehicle_type,
                "vehicle_number": dp.vehicle_number,
                "approval_status": dp.approval_status,
                "is_available": dp.is_available,
                "is_active": u.is_active,
                "total_deliveries": dp.total_deliveries,
                "total_earnings": dp.total_earnings,
            }
            for dp, u in delivery_profiles
        ],
        "surplus_items": [
            {
                "id": s.id,
                "title": s.title,
                "restaurant_name": r.name,
                "original_price": s.original_price,
                "discounted_price": s.discounted_price,
                "quantity_available": s.quantity_available,
                "safety_checked": s.safety_checked,
                "safety_status": s.safety_status,
                "safety_notes": s.safety_notes,
                "expires_at": s.expires_at,
            }
            for s, r in pending_surplus
        ],
        "recent_orders": [serialize_order(o, db) for o in recent_orders],
        "recent_payments": recent_payments,
        "complaints": complaints,
        "coupons": coupons,
        "colleges": colleges,
        "content_reports": reports,
        "audit_logs": audit_logs,
        "suspicious_activities": suspicious_logs,
        "system_settings": settings_rows,
        "demand_forecast": forecast,
    }


@router.post("/admin/students/{user_id}/verify")
def admin_verify_student(
    user_id: int,
    approve: bool = True,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Approve or reject student verification status."""
    student = db.query(User).filter(User.id == user_id, User.role == "student").first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    student.is_verified = approve
    student.verification_status = "verified" if approve else "rejected"
    log_audit(
        db,
        user_id=current_user.id,
        action="admin_student_verification",
        resource_type="user",
        resource_id=student.id,
        details=f"Set verification_status={student.verification_status}",
    )
    db.commit()
    return {"id": student.id, "verification_status": student.verification_status}


@router.post("/admin/users/{user_id}/status")
def admin_toggle_user_active(
    user_id: int,
    is_active: bool,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Suspend or reactivate a platform account."""
    if user_id == current_user.id and not is_active:
        raise HTTPException(status_code=400, detail="Admin cannot suspend their own account")
    target = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.is_active = is_active
    log_audit(
        db,
        user_id=current_user.id,
        action="admin_user_status_changed",
        resource_type="user",
        resource_id=target.id,
        details=f"Set is_active={is_active}",
        severity="warning" if not is_active else "info",
    )
    db.commit()
    return {"id": target.id, "is_active": target.is_active}


@router.post("/admin/restaurants/{restaurant_id}/approval")
def admin_approve_restaurant(
    restaurant_id: int,
    payload: PartnerApprovalRequest,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Approve, reject, or suspend a restaurant partner."""
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    rest.approval_status = payload.approval_status
    rest.is_open = payload.approval_status == "approved"
    if rest.owner_id:
        owner = db.query(User).filter(User.id == rest.owner_id).first()
        if owner:
            owner.is_verified = payload.approval_status == "approved"
            owner.verification_status = payload.approval_status
            create_notification(
                db,
                user_id=owner.id,
                title=f"Restaurant {payload.approval_status.title()}",
                message=f"Your restaurant '{rest.name}' is now {payload.approval_status}.",
                category="admin_approval",
                link="/partner",
            )
    log_audit(
        db,
        user_id=current_user.id,
        action="admin_restaurant_approval",
        resource_type="restaurant",
        resource_id=rest.id,
        details=f"Restaurant {rest.name} -> {payload.approval_status}",
    )
    db.commit()
    return {"id": rest.id, "approval_status": rest.approval_status}


@router.post("/admin/delivery-partners/{user_id}/approval")
def admin_approve_delivery_partner(
    user_id: int,
    payload: PartnerApprovalRequest,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Approve, reject, or suspend a delivery partner."""
    dp = (
        db.query(DeliveryPartnerProfile)
        .filter(DeliveryPartnerProfile.user_id == user_id)
        .first()
    )
    user = db.query(User).filter(User.id == user_id, User.role == "delivery").first()
    if not dp or not user:
        raise HTTPException(status_code=404, detail="Delivery partner not found")
    dp.approval_status = payload.approval_status
    dp.is_available = payload.approval_status == "approved"
    dp.reviewed_by_admin_id = current_user.id
    user.is_verified = payload.approval_status == "approved"
    user.verification_status = payload.approval_status
    create_notification(
        db,
        user_id=user.id,
        title=f"Delivery Partner {payload.approval_status.title()}",
        message=f"Your rider profile has been {payload.approval_status}.",
        category="admin_approval",
        link="/delivery",
    )
    log_audit(
        db,
        user_id=current_user.id,
        action="admin_delivery_approval",
        resource_type="user",
        resource_id=user.id,
        details=f"Delivery partner {user.email} -> {payload.approval_status}",
    )
    db.commit()
    return {"user_id": user.id, "approval_status": dp.approval_status}


@router.post("/admin/surplus/{surplus_id}/safety")
def admin_review_surplus_safety(
    surplus_id: int,
    payload: SurplusSafetyReviewRequest,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Food safety inspection approval/rejection for surplus food batches."""
    surplus = db.query(SurplusItem).filter(SurplusItem.id == surplus_id).first()
    if not surplus:
        raise HTTPException(status_code=404, detail="Surplus item not found")
    now = datetime.now(timezone.utc)
    surplus.safety_status = payload.safety_status
    surplus.safety_checked = payload.safety_status == "approved"
    surplus.safety_notes = payload.safety_notes.strip()
    surplus.inspected_by_admin_id = current_user.id
    surplus.inspected_at = now
    if payload.safety_status == "rejected":
        surplus.is_active = False

    log_audit(
        db,
        user_id=current_user.id,
        action="surplus_safety_reviewed",
        resource_type="surplus_item",
        resource_id=surplus.id,
        details=f"Safety status -> {payload.safety_status}",
    )
    db.commit()
    return {
        "id": surplus.id,
        "safety_status": surplus.safety_status,
        "safety_checked": surplus.safety_checked,
    }


@router.post("/admin/colleges", status_code=201)
def admin_add_college(
    payload: CollegeCreate,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Onboard a new college campus."""
    if db.query(College).filter(College.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="College already exists")
    col = College(**payload.model_dump())
    db.add(col)
    db.flush()
    db.add(
        PickupPoint(
            college_id=col.id,
            name=f"{col.short_name} Main Gate",
            zone_type="Gate",
            landmark="Main Security Gate",
        )
    )
    db.commit()
    db.refresh(col)
    return col


@router.post("/admin/coupons", status_code=201)
def admin_create_coupon(
    payload: CouponCreate,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Create a new platform or campus-specific student coupon."""
    code = payload.code.strip().upper()
    if db.query(Coupon).filter(Coupon.code == code).first():
        raise HTTPException(status_code=400, detail="Coupon code already exists")
    coupon = Coupon(
        code=code,
        title=payload.title,
        description=payload.description,
        discount_type=payload.discount_type,
        discount_value=payload.discount_value,
        min_order_amount=payload.min_order_amount,
        max_discount=payload.max_discount,
        college_id=payload.college_id,
        promo_tag=payload.promo_tag,
        points_cost=payload.points_cost,
        expires_at=datetime.now(timezone.utc) + timedelta(days=60),
    )
    db.add(coupon)
    db.commit()
    db.refresh(coupon)
    return coupon


@router.post("/admin/reports/{report_id}/moderate")
def moderate_reported_content(
    report_id: int,
    action: str = Query(pattern="^(hide|dismiss)$"),
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Moderate flagged community post or review."""
    rep = db.query(ContentReport).filter(ContentReport.id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    rep.reviewed_by_admin_id = current_user.id
    if action == "hide":
        rep.status = "action_taken"
        if rep.post_id:
            post = db.query(CommunityPost).filter(CommunityPost.id == rep.post_id).first()
            if post:
                post.is_hidden = True
        if rep.review_id:
            rev = db.query(Review).filter(Review.id == rep.review_id).first()
            if rev:
                rev.is_deleted = True
    else:
        rep.status = "dismissed"
    db.commit()
    return {"id": rep.id, "status": rep.status}


@router.put("/admin/settings")
def upsert_system_setting(
    payload: SystemSettingUpdate,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Create or update a platform configuration setting."""
    row = db.query(SystemSetting).filter(SystemSetting.key == payload.key.strip()).first()
    if not row:
        row = SystemSetting(
            key=payload.key.strip(),
            value=payload.value.strip(),
            description=payload.description or "",
            updated_by_user_id=current_user.id,
        )
        db.add(row)
    else:
        row.value = payload.value.strip()
        if payload.description is not None:
            row.description = payload.description
        row.updated_by_user_id = current_user.id
    log_audit(
        db,
        user_id=current_user.id,
        action="system_setting_updated",
        resource_type="system_setting",
        resource_id=row.key,
        details=f"Set {row.key}={row.value}",
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/complaints", status_code=201)
def submit_complaint(
    payload: ComplaintCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow students to file a delivery or order support ticket."""
    comp = Complaint(
        user_id=current_user.id,
        order_id=payload.order_id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return comp


@router.get("/complaints/my")
def list_my_complaints(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List complaints submitted by the authenticated user."""
    return (
        db.query(Complaint)
        .filter(Complaint.user_id == current_user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )


@router.patch("/admin/complaints/{complaint_id}")
def resolve_complaint(
    complaint_id: int,
    payload: ComplaintResolveRequest,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Update complaint resolution status from Admin Dashboard."""
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Complaint not found")
    comp.status = payload.status
    comp.resolution_notes = payload.resolution_notes
    create_notification(
        db,
        user_id=comp.user_id,
        title=f"Support Ticket #{comp.id} {payload.status.title()}",
        message=payload.resolution_notes[:200],
        category="support",
        link="/orders",
    )
    db.commit()
    db.refresh(comp)
    return comp
