"""Pydantic request and response schemas for Swiggy Campus Connect."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


# ========================
# AUTH & PROFILE SCHEMAS
# ========================


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str | None = None
    role: str
    college_id: int | None
    college_email: str | None
    is_verified: bool
    verification_status: str
    hostel_or_building: str | None
    dietary_preference: str
    daily_budget: float
    loyalty_points: int
    loyalty_tier: str
    referral_code: str
    is_active: bool

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserOut


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    role: str = "student"  # Checked strictly in router; admin is always 403
    phone: str | None = Field(default=None, max_length=20)
    college_id: int | None = None
    college_email: str | None = None
    hostel_or_building: str | None = None
    dietary_preference: Literal["all", "veg", "non_veg"] = "all"
    daily_budget: float = Field(default=150.0, ge=40.0, le=2000.0)
    referral_code: str | None = None


class PartnerRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    role: Literal["restaurant", "delivery"]
    college_id: int
    # Restaurant fields
    restaurant_name: str | None = Field(default=None, max_length=150)
    cuisine: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=250)
    fssai_license: str | None = Field(default=None, max_length=60)
    gst_number: str | None = Field(default=None, max_length=40)
    # Delivery partner fields
    vehicle_type: str | None = Field(default="bicycle", max_length=40)
    vehicle_number: str | None = Field(default=None, max_length=40)
    license_number: str | None = Field(default=None, max_length=60)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=100)


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class OtpRequestSchema(BaseModel):
    email: EmailStr
    college_id: int | None = None
    purpose: Literal["email_verify", "password_reset"] = "email_verify"


class OtpVerifyCollegeSchema(BaseModel):
    college_email: EmailStr
    college_id: int
    otp_code: str = Field(min_length=6, max_length=6)


class PasswordResetConfirmSchema(BaseModel):
    email: EmailStr
    otp_code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=100)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    college_id: int | None = None
    college_email: str | None = None
    hostel_or_building: str | None = None
    dietary_preference: Literal["all", "veg", "non_veg"] | None = None
    daily_budget: float | None = Field(default=None, ge=40.0, le=2000.0)


# ========================
# CAMPUS & CATALOG SCHEMAS
# ========================


class PickupPointOut(BaseModel):
    id: int
    college_id: int
    name: str
    zone_type: str
    landmark: str
    latitude: float
    longitude: float
    is_active: bool
    capacity_per_slot: int

    model_config = {"from_attributes": True}


class CollegeOut(BaseModel):
    id: int
    name: str
    short_name: str
    city: str
    email_domain: str
    address: str
    is_active: bool
    pickup_points: list[PickupPointOut] = []

    model_config = {"from_attributes": True}


class CollegeCreate(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    short_name: str = Field(min_length=2, max_length=50)
    city: str = Field(min_length=2, max_length=100)
    email_domain: str = Field(min_length=3, max_length=100)
    address: str = Field(min_length=5, max_length=300)


class MenuItemOut(BaseModel):
    id: int
    restaurant_id: int
    restaurant_name: str | None = None
    restaurant_rating: float | None = None
    distance_km: float | None = None
    delivery_fee: float | None = None
    avg_prep_mins: int | None = None
    name: str
    description: str
    category: str
    meal_slot: str
    price: float
    original_price: float
    is_veg: bool
    is_available: bool
    is_student_special: bool
    is_combo: bool = False
    calories: int
    tags: str
    image_url: str | None = None
    stock_quantity: int = 100
    order_count: int

    model_config = {"from_attributes": True}


class MenuItemCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(min_length=4, max_length=600)
    category: str = Field(min_length=2, max_length=80)
    meal_slot: Literal["breakfast", "lunch", "dinner", "snacks", "late_night"] = "lunch"
    price: float = Field(gt=0)
    original_price: float = Field(gt=0)
    is_veg: bool = True
    is_available: bool = True
    is_student_special: bool = False
    is_combo: bool = False
    calories: int = Field(default=450, ge=20, le=3000)
    tags: str = ""
    stock_quantity: int = Field(default=100, ge=0, le=5000)


class MenuItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    meal_slot: Literal["breakfast", "lunch", "dinner", "snacks", "late_night"] | None = None
    price: float | None = Field(default=None, gt=0)
    original_price: float | None = Field(default=None, gt=0)
    is_veg: bool | None = None
    is_available: bool | None = None
    is_student_special: bool | None = None
    is_combo: bool | None = None
    description: str | None = None
    stock_quantity: int | None = Field(default=None, ge=0, le=5000)


class RestaurantProfileUpdate(BaseModel):
    name: str | None = None
    cuisine: str | None = None
    description: str | None = None
    address: str | None = None
    phone: str | None = None
    avg_prep_mins: int | None = Field(default=None, ge=5, le=120)
    delivery_fee: float | None = Field(default=None, ge=0, le=100)
    is_open: bool | None = None
    participates_group_discount: bool | None = None
    delivers_late_night: bool | None = None


class RestaurantOut(BaseModel):
    id: int
    owner_id: int | None
    college_id: int
    name: str
    cuisine: str
    description: str
    address: str
    distance_km: float
    avg_prep_mins: int
    delivery_fee: float
    rating: float
    total_ratings: int
    is_open: bool
    approval_status: str
    participates_group_discount: bool
    delivers_late_night: bool

    model_config = {"from_attributes": True}


class SurplusItemOut(BaseModel):
    id: int
    restaurant_id: int
    restaurant_name: str | None = None
    menu_item_id: int | None
    title: str
    original_price: float
    discounted_price: float
    quantity_available: int
    reserved_quantity: int = 0
    expires_at: datetime
    safety_checked: bool
    safety_status: str = "pending_inspection"
    safety_notes: str
    is_active: bool

    model_config = {"from_attributes": True}


class SurplusItemCreate(BaseModel):
    menu_item_id: int | None = None
    title: str = Field(min_length=4, max_length=160)
    original_price: float = Field(gt=0)
    discounted_price: float = Field(gt=0)
    quantity_available: int = Field(ge=1, le=500)
    hours_until_expiry: int = Field(default=3, ge=1, le=12)
    safety_notes: str = "Prepared today; awaiting campus food safety check"


class SurplusReserveRequest(BaseModel):
    quantity: int = Field(default=1, ge=1, le=10)


class SurplusSafetyReviewRequest(BaseModel):
    safety_status: Literal["approved", "rejected"]
    safety_notes: str = Field(min_length=4, max_length=250)


class CouponOut(BaseModel):
    id: int
    code: str
    title: str
    description: str
    discount_type: str
    discount_value: float
    min_order_amount: float
    max_discount: float
    college_id: int | None
    student_only: bool
    promo_tag: str
    points_cost: int
    is_active: bool
    expires_at: datetime

    model_config = {"from_attributes": True}


class CouponCreate(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=4, max_length=250)
    discount_type: Literal["percent", "flat"] = "percent"
    discount_value: float = Field(gt=0)
    min_order_amount: float = Field(default=99.0, ge=0)
    max_discount: float = Field(default=100.0, ge=0)
    college_id: int | None = None
    promo_tag: str = "STUDENT"
    points_cost: int = Field(default=0, ge=0)


# ========================
# CART, ORDER & PAYMENT SCHEMAS
# ========================


class CartSyncItem(BaseModel):
    menu_item_id: int | None = None
    surplus_item_id: int | None = None
    quantity: int = Field(ge=1, le=20)


class CartSyncRequest(BaseModel):
    restaurant_id: int | None = None
    items: list[CartSyncItem] = []


class OrderItemCreate(BaseModel):
    menu_item_id: int | None = None
    surplus_item_id: int | None = None
    quantity: int = Field(ge=1, le=20)


class CreateOrderRequest(BaseModel):
    restaurant_id: int
    pickup_point_id: int
    items: list[OrderItemCreate] = Field(min_length=1)
    coupon_code: str | None = None
    notes: str | None = Field(default=None, max_length=250)
    order_type: Literal["individual", "surplus"] = "individual"
    idempotency_key: str | None = Field(default=None, max_length=80)


class OrderCancelRequest(BaseModel):
    reason: str = Field(default="Cancelled by student", max_length=250)


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int | None
    surplus_item_id: int | None
    item_name: str
    quantity: int
    unit_price: float
    total_price: float
    ordered_by_user_id: int | None

    model_config = {"from_attributes": True}


class OrderStatusHistoryOut(BaseModel):
    id: int
    from_status: str | None
    to_status: str
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    order_code: str
    user_id: int
    restaurant_id: int
    restaurant_name: str | None = None
    college_id: int
    pickup_point_id: int
    pickup_point_name: str | None = None
    delivery_partner_id: int | None
    group_order_id: int | None
    order_type: str
    status: str
    payment_status: str = "pending"
    subtotal: float
    discount_amount: float
    tax_amount: float = 0.0
    delivery_fee: float
    total_amount: float
    coupon_code: str | None
    qr_token: str
    qr_verified: bool
    qr_expires_at: datetime | None = None
    qr_image_base64: str | None = None
    estimated_arrival_mins: int
    notes: str | None
    created_at: datetime
    items: list[OrderItemOut] = []
    status_history: list[OrderStatusHistoryOut] = []

    model_config = {"from_attributes": True}


class PaymentCreateOrderRequest(BaseModel):
    order_id: int | None = None
    group_order_id: int | None = None
    idempotency_key: str | None = Field(default=None, max_length=80)


class PaymentVerifyRequest(BaseModel):
    gateway_order_id: str
    gateway_payment_id: str
    gateway_signature: str
    simulate_failure: bool = False


class PaymentOut(BaseModel):
    id: int
    order_id: int | None
    group_order_id: int | None
    user_id: int
    gateway: str
    gateway_order_id: str
    gateway_payment_id: str | None
    amount: float
    currency: str
    status: str
    is_sandbox: bool
    webhook_verified: bool
    restaurant_settlement_amount: float
    platform_fee: float
    settlement_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class QrVerifyRequest(BaseModel):
    qr_token: str = Field(min_length=6, max_length=120)


# ========================
# GROUP ORDER SCHEMAS
# ========================


class CreateGroupOrderRequest(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    restaurant_id: int
    pickup_point_id: int
    expires_in_hours: int = Field(default=3, ge=1, le=24)
    notes: str | None = Field(default=None, max_length=250)


class JoinGroupOrderRequest(BaseModel):
    invite_code: str = Field(min_length=4, max_length=16)


class AddGroupCartItemRequest(BaseModel):
    menu_item_id: int
    quantity: int = Field(default=1, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=180)


class UpdateGroupCartItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=10)
    notes: str | None = Field(default=None, max_length=180)


class GroupMemberOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    subtotal: float = 0.0
    share_amount: float
    payment_status: str
    payment_reference: str | None = None


class GroupCartItemOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    menu_item_id: int
    item_name: str
    quantity: int
    unit_price: float
    line_total: float
    notes: str | None = None


class GroupOrderOut(BaseModel):
    id: int
    invite_code: str
    title: str
    host_user_id: int
    restaurant_id: int
    restaurant_name: str
    college_id: int
    pickup_point_id: int
    pickup_point_name: str
    status: str
    discount_percent: float
    discount_reason: str
    next_tier_hint: str
    subtotal: float
    tax_amount: float = 0.0
    delivery_fee: float
    discount_amount: float
    total_amount: float
    created_at: datetime
    expires_at: datetime
    members: list[GroupMemberOut] = []
    cart_items: list[GroupCartItemOut] = []


# ========================
# AI, COMMUNITY & ADMIN SCHEMAS
# ========================


class BudgetPlanRequest(BaseModel):
    budget: float = Field(ge=50, le=5000)
    mode: Literal["daily", "weekly"] = "daily"
    college_id: int | None = None
    dietary_preference: Literal["all", "veg", "non_veg"] = "all"


class ChatbotRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    college_id: int | None = None


class ReviewCreate(BaseModel):
    restaurant_id: int
    order_id: int | None = None
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=4, max_length=500)
    recommended_dish: str | None = None


class CommunityPostCreate(BaseModel):
    college_id: int
    title: str = Field(min_length=4, max_length=160)
    content: str = Field(min_length=6, max_length=800)
    category: Literal["review", "deal_alert", "campus_event", "food_share"] = "review"


class CommunityCommentCreate(BaseModel):
    content: str = Field(min_length=2, max_length=400)


class ContentReportCreate(BaseModel):
    post_id: int | None = None
    review_id: int | None = None
    reason: str = Field(min_length=4, max_length=250)


class ComplaintCreate(BaseModel):
    order_id: int | None = None
    subject: str = Field(min_length=4, max_length=150)
    description: str = Field(min_length=6, max_length=600)


class ComplaintResolveRequest(BaseModel):
    status: Literal["open", "in_review", "resolved"]
    resolution_notes: str = Field(min_length=3, max_length=500)


class PartnerApprovalRequest(BaseModel):
    approval_status: Literal["approved", "rejected", "suspended"]
    notes: str | None = None


class SystemSettingUpdate(BaseModel):
    key: str = Field(min_length=2, max_length=80)
    value: str = Field(min_length=1, max_length=250)
    description: str | None = None
