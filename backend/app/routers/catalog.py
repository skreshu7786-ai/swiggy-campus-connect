"""Budget-friendly food discovery, restaurant comparison, surplus meals, and coupons."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    Coupon,
    FoodCategory,
    MenuItem,
    Restaurant,
    SurplusItem,
    SurplusReservation,
    User,
)
from app.schemas import CouponOut, MenuItemOut, RestaurantOut, SurplusItemOut, SurplusReserveRequest

router = APIRouter(prefix="/api/catalog", tags=["Catalog & Discovery"])


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    """List active food categories."""
    return (
        db.query(FoodCategory)
        .filter(FoodCategory.is_active.is_(True))
        .order_by(FoodCategory.display_order.asc(), FoodCategory.name.asc())
        .all()
    )


@router.get("/restaurants", response_model=list[RestaurantOut])
def list_restaurants(
    college_id: int | None = Query(default=None),
    late_night_only: bool = Query(default=False),
    min_rating: float | None = Query(default=None),
    max_distance_km: float | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List approved campus partner restaurants."""
    query = db.query(Restaurant).filter(
        Restaurant.is_deleted.is_(False),
        Restaurant.approval_status == "approved",
    )
    if college_id:
        query = query.filter(Restaurant.college_id == college_id)
    if late_night_only:
        query = query.filter(Restaurant.delivers_late_night.is_(True))
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    if max_distance_km is not None:
        query = query.filter(Restaurant.distance_km <= max_distance_km)
    return query.order_by(Restaurant.rating.desc()).all()


@router.get("/meals", response_model=list[MenuItemOut])
def discover_meals(
    college_id: int | None = Query(default=None),
    restaurant_id: int | None = Query(default=None),
    max_price: float | None = Query(default=None),
    meal_slot: str | None = Query(default=None),
    category: str | None = Query(default=None),
    is_veg: bool | None = Query(default=None),
    min_rating: float | None = Query(default=None),
    max_distance_km: float | None = Query(default=None),
    student_special_only: bool = Query(default=False),
    combo_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="price_asc"),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Discover affordable available meals under ₹49/₹79/₹99/₹149/₹199 with multi-criteria filtering."""
    query = (
        db.query(MenuItem, Restaurant)
        .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
        .filter(
            MenuItem.is_available.is_(True),
            MenuItem.is_deleted.is_(False),
            MenuItem.stock_quantity > 0,
            Restaurant.is_open.is_(True),
            Restaurant.is_deleted.is_(False),
            Restaurant.approval_status == "approved",
        )
    )
    if college_id:
        query = query.filter(Restaurant.college_id == college_id)
    if restaurant_id:
        query = query.filter(MenuItem.restaurant_id == restaurant_id)
    if max_price is not None:
        query = query.filter(MenuItem.price <= max_price)
    if meal_slot:
        query = query.filter(MenuItem.meal_slot == meal_slot)
    if category:
        query = query.filter(MenuItem.category.ilike(f"%{category.strip()}%"))
    if is_veg is not None:
        query = query.filter(MenuItem.is_veg.is_(is_veg))
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    if max_distance_km is not None:
        query = query.filter(Restaurant.distance_km <= max_distance_km)
    if student_special_only:
        query = query.filter(MenuItem.is_student_special.is_(True))
    if combo_only:
        query = query.filter((MenuItem.is_combo.is_(True)) | (MenuItem.category.ilike("%combo%")))
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            MenuItem.name.ilike(pattern)
            | MenuItem.description.ilike(pattern)
            | MenuItem.tags.ilike(pattern)
            | MenuItem.category.ilike(pattern)
            | Restaurant.name.ilike(pattern)
        )

    if sort_by == "price_desc":
        query = query.order_by(MenuItem.price.desc())
    elif sort_by == "popular":
        query = query.order_by(MenuItem.order_count.desc())
    elif sort_by == "rating":
        query = query.order_by(Restaurant.rating.desc(), MenuItem.price.asc())
    elif sort_by == "distance":
        query = query.order_by(Restaurant.distance_km.asc(), MenuItem.price.asc())
    else:
        query = query.order_by(MenuItem.price.asc())

    rows = query.offset(offset).limit(limit).all()
    return [
        MenuItemOut(
            id=item.id,
            restaurant_id=item.restaurant_id,
            restaurant_name=rest.name,
            restaurant_rating=rest.rating,
            distance_km=rest.distance_km,
            delivery_fee=rest.delivery_fee,
            avg_prep_mins=rest.avg_prep_mins,
            name=item.name,
            description=item.description,
            category=item.category,
            meal_slot=item.meal_slot,
            price=item.price,
            original_price=item.original_price,
            is_veg=item.is_veg,
            is_available=item.is_available,
            is_student_special=item.is_student_special,
            is_combo=item.is_combo,
            calories=item.calories,
            tags=item.tags,
            image_url=item.image_url,
            stock_quantity=item.stock_quantity,
            order_count=item.order_count,
        )
        for item, rest in rows
    ]


@router.get("/compare")
def compare_restaurant_prices(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Compare approved restaurant average meal price, cheapest item, delivery fee, and rating."""
    query = db.query(Restaurant).filter(
        Restaurant.is_deleted.is_(False),
        Restaurant.approval_status == "approved",
    )
    if college_id:
        query = query.filter(Restaurant.college_id == college_id)
    restaurants = query.all()
    comparison = []
    for rest in restaurants:
        items = [m for m in rest.menu_items if m.is_available and not m.is_deleted]
        if not items:
            continue
        prices = [m.price for m in items]
        comparison.append(
            {
                "restaurant_id": rest.id,
                "restaurant_name": rest.name,
                "cuisine": rest.cuisine,
                "rating": rest.rating,
                "delivery_fee": rest.delivery_fee,
                "distance_km": rest.distance_km,
                "min_meal_price": min(prices),
                "avg_meal_price": round(sum(prices) / len(prices), 1),
                "meals_under_99": sum(1 for p in prices if p <= 99),
                "delivers_late_night": rest.delivers_late_night,
            }
        )
    comparison.sort(key=lambda x: x["avg_meal_price"])
    return comparison


@router.get("/surplus", response_model=list[SurplusItemOut])
def list_surplus_food(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List active, safety-approved end-of-day surplus meals and auto-deactivate expired batches."""
    now = datetime.now(timezone.utc)
    # Automatically deactivate expired surplus batches
    expired = (
        db.query(SurplusItem)
        .filter(SurplusItem.is_active.is_(True), SurplusItem.expires_at <= now)
        .all()
    )
    if expired:
        for ex in expired:
            ex.is_active = False
        db.commit()

    query = (
        db.query(SurplusItem, Restaurant)
        .join(Restaurant, SurplusItem.restaurant_id == Restaurant.id)
        .filter(
            SurplusItem.is_active.is_(True),
            SurplusItem.safety_checked.is_(True),
            SurplusItem.safety_status == "approved",
            SurplusItem.quantity_available > 0,
            SurplusItem.expires_at > now,
            Restaurant.is_deleted.is_(False),
            Restaurant.approval_status == "approved",
        )
    )
    if college_id:
        query = query.filter(Restaurant.college_id == college_id)
    rows = query.order_by(SurplusItem.expires_at.asc()).all()
    return [
        SurplusItemOut(
            id=s.id,
            restaurant_id=s.restaurant_id,
            restaurant_name=r.name,
            menu_item_id=s.menu_item_id,
            title=s.title,
            original_price=s.original_price,
            discounted_price=s.discounted_price,
            quantity_available=s.quantity_available,
            reserved_quantity=s.reserved_quantity,
            expires_at=s.expires_at,
            safety_checked=s.safety_checked,
            safety_status=s.safety_status,
            safety_notes=s.safety_notes,
            is_active=s.is_active,
        )
        for s, r in rows
    ]


@router.post("/surplus/{surplus_id}/reserve")
def reserve_surplus_item(
    surplus_id: int,
    payload: SurplusReserveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a 10-minute stock reservation for a safety-approved surplus batch."""
    now = datetime.now(timezone.utc)
    surplus = (
        db.query(SurplusItem)
        .filter(SurplusItem.id == surplus_id)
        .with_for_update()
        .first()
    )
    if not surplus or not surplus.is_active or surplus.expires_at <= now:
        raise HTTPException(status_code=404, detail="Surplus item unavailable or expired")
    if surplus.safety_status != "approved" or not surplus.safety_checked:
        raise HTTPException(status_code=400, detail="Surplus item pending food safety approval")
    if surplus.quantity_available < payload.quantity:
        raise HTTPException(status_code=400, detail="Insufficient surplus quantity available")

    surplus.reserved_quantity += payload.quantity
    reservation = SurplusReservation(
        surplus_item_id=surplus.id,
        user_id=current_user.id,
        quantity=payload.quantity,
        status="reserved",
        expires_at=now + timedelta(minutes=10),
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return {
        "reservation_id": reservation.id,
        "surplus_item_id": surplus.id,
        "quantity": reservation.quantity,
        "expires_at": reservation.expires_at,
    }


@router.get("/coupons", response_model=list[CouponOut])
def list_coupons(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List active student-exclusive coupons, exam offers, and campus fest promos."""
    now = datetime.now(timezone.utc)
    query = db.query(Coupon).filter(Coupon.is_active.is_(True), Coupon.expires_at > now)
    if college_id:
        query = query.filter((Coupon.college_id == college_id) | (Coupon.college_id.is_(None)))
    return query.order_by(Coupon.points_cost.asc(), Coupon.discount_value.desc()).all()
