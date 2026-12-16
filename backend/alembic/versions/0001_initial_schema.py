"""Initial 18-table schema matching original Swiggy Campus Connect baseline.

Revision ID: 0001_initial
Revises: None
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if not _table_exists("colleges"):
        op.create_table(
            "colleges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(200), nullable=False, unique=True),
            sa.Column("short_name", sa.String(50), nullable=False),
            sa.Column("city", sa.String(100), nullable=False),
            sa.Column("email_domain", sa.String(100), nullable=False),
            sa.Column("address", sa.String(300), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("pickup_points"):
        op.create_table(
            "pickup_points",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("zone_type", sa.String(50), nullable=False),
            sa.Column("landmark", sa.String(200), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("capacity_per_slot", sa.Integer(), nullable=False, server_default="30"),
        )
    if not _table_exists("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("email", sa.String(180), nullable=False, unique=True),
            sa.Column("password_hash", sa.String(255), nullable=False),
            sa.Column("role", sa.String(30), nullable=False, server_default="student"),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=True),
            sa.Column("college_email", sa.String(180), nullable=True),
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("verification_status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("hostel_or_building", sa.String(150), nullable=True),
            sa.Column("dietary_preference", sa.String(30), nullable=False, server_default="all"),
            sa.Column("daily_budget", sa.Float(), nullable=False, server_default="150"),
            sa.Column("loyalty_points", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("loyalty_tier", sa.String(30), nullable=False, server_default="Bronze"),
            sa.Column("referral_code", sa.String(30), nullable=False, unique=True),
            sa.Column("referred_by", sa.String(30), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("restaurants"):
        op.create_table(
            "restaurants",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("cuisine", sa.String(120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("address", sa.String(250), nullable=False),
            sa.Column("distance_km", sa.Float(), nullable=False, server_default="1.2"),
            sa.Column("avg_prep_mins", sa.Integer(), nullable=False, server_default="20"),
            sa.Column("delivery_fee", sa.Float(), nullable=False, server_default="15"),
            sa.Column("rating", sa.Float(), nullable=False, server_default="4.3"),
            sa.Column("total_ratings", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("participates_group_discount", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("delivers_late_night", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("menu_items"):
        op.create_table(
            "menu_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("category", sa.String(80), nullable=False),
            sa.Column("meal_slot", sa.String(30), nullable=False, server_default="lunch"),
            sa.Column("price", sa.Float(), nullable=False),
            sa.Column("original_price", sa.Float(), nullable=False),
            sa.Column("is_veg", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_student_special", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("calories", sa.Integer(), nullable=False, server_default="450"),
            sa.Column("tags", sa.String(250), nullable=False, server_default=""),
            sa.Column("order_count", sa.Integer(), nullable=False, server_default="0"),
        )
    if not _table_exists("surplus_items"):
        op.create_table(
            "surplus_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=False),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=True),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("original_price", sa.Float(), nullable=False),
            sa.Column("discounted_price", sa.Float(), nullable=False),
            sa.Column("quantity_available", sa.Integer(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("safety_checked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("safety_notes", sa.String(250), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("coupons"):
        op.create_table(
            "coupons",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(40), nullable=False, unique=True),
            sa.Column("title", sa.String(140), nullable=False),
            sa.Column("description", sa.String(250), nullable=False),
            sa.Column("discount_type", sa.String(20), nullable=False, server_default="percent"),
            sa.Column("discount_value", sa.Float(), nullable=False),
            sa.Column("min_order_amount", sa.Float(), nullable=False, server_default="99"),
            sa.Column("max_discount", sa.Float(), nullable=False, server_default="100"),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=True),
            sa.Column("student_only", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("promo_tag", sa.String(50), nullable=False, server_default="STUDENT"),
            sa.Column("points_cost", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
    if not _table_exists("group_orders"):
        op.create_table(
            "group_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("invite_code", sa.String(16), nullable=False, unique=True),
            sa.Column("title", sa.String(150), nullable=False),
            sa.Column("host_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=False),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=False),
            sa.Column("pickup_point_id", sa.Integer(), sa.ForeignKey("pickup_points.id"), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="open"),
            sa.Column("discount_percent", sa.Float(), nullable=False, server_default="0"),
            sa.Column("total_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
    if not _table_exists("group_order_members"):
        op.create_table(
            "group_order_members",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("group_order_id", sa.Integer(), sa.ForeignKey("group_orders.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("share_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("payment_status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("group_order_id", "user_id", name="uq_group_member"),
        )
    if not _table_exists("group_order_cart_items"):
        op.create_table(
            "group_order_cart_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("group_order_id", sa.Integer(), sa.ForeignKey("group_orders.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("unit_price", sa.Float(), nullable=False),
        )
    if not _table_exists("orders"):
        op.create_table(
            "orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_code", sa.String(30), nullable=False, unique=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=False),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=False),
            sa.Column("pickup_point_id", sa.Integer(), sa.ForeignKey("pickup_points.id"), nullable=False),
            sa.Column("delivery_partner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("group_order_id", sa.Integer(), sa.ForeignKey("group_orders.id"), nullable=True),
            sa.Column("order_type", sa.String(30), nullable=False, server_default="individual"),
            sa.Column("status", sa.String(30), nullable=False, server_default="placed"),
            sa.Column("subtotal", sa.Float(), nullable=False),
            sa.Column("discount_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("delivery_fee", sa.Float(), nullable=False, server_default="15"),
            sa.Column("total_amount", sa.Float(), nullable=False),
            sa.Column("coupon_code", sa.String(40), nullable=True),
            sa.Column("qr_token", sa.String(80), nullable=False, unique=True),
            sa.Column("qr_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("estimated_arrival_mins", sa.Integer(), nullable=False, server_default="25"),
            sa.Column("notes", sa.String(250), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("order_items"):
        op.create_table(
            "order_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=True),
            sa.Column("surplus_item_id", sa.Integer(), sa.ForeignKey("surplus_items.id"), nullable=True),
            sa.Column("item_name", sa.String(150), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("unit_price", sa.Float(), nullable=False),
            sa.Column("total_price", sa.Float(), nullable=False),
            sa.Column("ordered_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        )
    if not _table_exists("reviews"):
        op.create_table(
            "reviews",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=False),
            sa.Column("rating", sa.Integer(), nullable=False),
            sa.Column("comment", sa.Text(), nullable=False),
            sa.Column("recommended_dish", sa.String(120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("community_posts"):
        op.create_table(
            "community_posts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("category", sa.String(40), nullable=False, server_default="review"),
            sa.Column("likes_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("loyalty_transactions"):
        op.create_table(
            "loyalty_transactions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("points", sa.Integer(), nullable=False),
            sa.Column("tx_type", sa.String(30), nullable=False),
            sa.Column("description", sa.String(220), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _table_exists("weekly_challenges"):
        op.create_table(
            "weekly_challenges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("title", sa.String(140), nullable=False),
            sa.Column("description", sa.String(240), nullable=False),
            sa.Column("target_orders", sa.Integer(), nullable=False),
            sa.Column("reward_points", sa.Integer(), nullable=False),
            sa.Column("badge_name", sa.String(80), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if not _table_exists("challenge_progress"):
        op.create_table(
            "challenge_progress",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("challenge_id", sa.Integer(), sa.ForeignKey("weekly_challenges.id"), nullable=False),
            sa.Column("completed_orders", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_claimed", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.UniqueConstraint("user_id", "challenge_id", name="uq_user_challenge"),
        )
    if not _table_exists("complaints"):
        op.create_table(
            "complaints",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("subject", sa.String(150), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="open"),
            sa.Column("resolution_notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    for table in [
        "complaints",
        "challenge_progress",
        "weekly_challenges",
        "loyalty_transactions",
        "community_posts",
        "reviews",
        "order_items",
        "orders",
        "group_order_cart_items",
        "group_order_members",
        "group_orders",
        "coupons",
        "surplus_items",
        "menu_items",
        "restaurants",
        "users",
        "pickup_points",
        "colleges",
    ]:
        if _table_exists(table):
            op.drop_table(table)
