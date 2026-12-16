"""Production upgrade: RBAC, Auth security, Payments, QR tokens, Delivery, Moderation, Audit logs.

Revision ID: 0002_production_upgrade
Revises: 0001_initial
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_production_upgrade"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_column(table: str, col: str) -> bool:
    if not _has_table(table):
        return False
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]
    return col in cols


def _add_col_if_missing(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def upgrade() -> None:
    # 1. Column additions on existing tables
    _add_col_if_missing("colleges", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("colleges", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("pickup_points", sa.Column("latitude", sa.Float(), nullable=False, server_default="12.9915"))
    _add_col_if_missing("pickup_points", sa.Column("longitude", sa.Float(), nullable=False, server_default="80.2337"))
    _add_col_if_missing("pickup_points", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))

    _add_col_if_missing("users", sa.Column("phone", sa.String(20), nullable=True))
    _add_col_if_missing("users", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("users", sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"))
    _add_col_if_missing("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("users", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("restaurants", sa.Column("phone", sa.String(20), nullable=True))
    _add_col_if_missing("restaurants", sa.Column("latitude", sa.Float(), nullable=False, server_default="12.9902"))
    _add_col_if_missing("restaurants", sa.Column("longitude", sa.Float(), nullable=False, server_default="80.2310"))
    _add_col_if_missing("restaurants", sa.Column("approval_status", sa.String(30), nullable=False, server_default="approved"))
    _add_col_if_missing("restaurants", sa.Column("fssai_license", sa.String(60), nullable=True))
    _add_col_if_missing("restaurants", sa.Column("gst_number", sa.String(40), nullable=True))
    _add_col_if_missing("restaurants", sa.Column("verification_doc_path", sa.String(300), nullable=True))
    _add_col_if_missing("restaurants", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("restaurants", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    if not _has_table("food_categories"):
        op.create_table(
            "food_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(80), nullable=False, unique=True),
            sa.Column("slug", sa.String(80), nullable=False, unique=True),
            sa.Column("description", sa.String(200), nullable=False, server_default=""),
            sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        )

    _add_col_if_missing("menu_items", sa.Column("category_id", sa.Integer(), sa.ForeignKey("food_categories.id"), nullable=True))
    _add_col_if_missing("menu_items", sa.Column("is_combo", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("menu_items", sa.Column("image_url", sa.String(300), nullable=True))
    _add_col_if_missing("menu_items", sa.Column("stock_quantity", sa.Integer(), nullable=False, server_default="100"))
    _add_col_if_missing("menu_items", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("menu_items", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("menu_items", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("surplus_items", sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"))
    _add_col_if_missing("surplus_items", sa.Column("safety_status", sa.String(30), nullable=False, server_default="pending_inspection"))
    _add_col_if_missing("surplus_items", sa.Column("inspected_by_admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    _add_col_if_missing("surplus_items", sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("coupons", sa.Column("usage_limit", sa.Integer(), nullable=False, server_default="1000"))
    _add_col_if_missing("coupons", sa.Column("times_used", sa.Integer(), nullable=False, server_default="0"))
    _add_col_if_missing("coupons", sa.Column("per_user_limit", sa.Integer(), nullable=False, server_default="1"))

    _add_col_if_missing("group_orders", sa.Column("tax_amount", sa.Float(), nullable=False, server_default="0"))
    _add_col_if_missing("group_orders", sa.Column("max_members", sa.Integer(), nullable=False, server_default="20"))
    _add_col_if_missing("group_orders", sa.Column("notes", sa.String(250), nullable=True))
    _add_col_if_missing("group_orders", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("group_order_members", sa.Column("payment_reference", sa.String(100), nullable=True))
    _add_col_if_missing("group_order_members", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("group_order_cart_items", sa.Column("notes", sa.String(180), nullable=True))
    _add_col_if_missing("group_order_cart_items", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    _add_col_if_missing("orders", sa.Column("payment_status", sa.String(30), nullable=False, server_default="pending"))
    _add_col_if_missing("orders", sa.Column("tax_amount", sa.Float(), nullable=False, server_default="0"))
    _add_col_if_missing("orders", sa.Column("idempotency_key", sa.String(80), nullable=True))
    _add_col_if_missing("orders", sa.Column("qr_expires_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("orders", sa.Column("qr_used_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("orders", sa.Column("cancellation_reason", sa.String(250), nullable=True))
    _add_col_if_missing("orders", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    _add_col_if_missing("orders", sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("orders", "status", type_=sa.String(40))

    _add_col_if_missing("reviews", sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True))
    _add_col_if_missing("reviews", sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=True))
    _add_col_if_missing("reviews", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))

    _add_col_if_missing("community_posts", sa.Column("is_flagged", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("community_posts", sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_col_if_missing("community_posts", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))

    _add_col_if_missing("loyalty_transactions", sa.Column("reference_id", sa.String(80), nullable=True))
    _add_col_if_missing("weekly_challenges", sa.Column("challenge_type", sa.String(20), nullable=False, server_default="weekly"))
    _add_col_if_missing("complaints", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    # 2. New Tables
    if not _has_table("roles"):
        op.create_table(
            "roles",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(30), nullable=False, unique=True),
            sa.Column("description", sa.String(200), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("permissions"):
        op.create_table(
            "permissions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(80), nullable=False, unique=True),
            sa.Column("description", sa.String(200), nullable=False),
        )
    if not _has_table("role_permissions"):
        op.create_table(
            "role_permissions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
            sa.Column("permission_id", sa.Integer(), sa.ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False),
            sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
        )
    if not _has_table("refresh_tokens"):
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("jti", sa.String(64), nullable=False, unique=True),
            sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("replaced_by_jti", sa.String(64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("otp_verifications"):
        op.create_table(
            "otp_verifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("email", sa.String(180), nullable=False),
            sa.Column("purpose", sa.String(30), nullable=False),
            sa.Column("otp_hash", sa.String(128), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("restaurant_verifications"):
        op.create_table(
            "restaurant_verifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False),
            sa.Column("document_type", sa.String(50), nullable=False),
            sa.Column("file_path", sa.String(300), nullable=False),
            sa.Column("original_filename", sa.String(200), nullable=False),
            sa.Column("mime_type", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("reviewed_by_admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("review_notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("delivery_partner_profiles"):
        op.create_table(
            "delivery_partner_profiles",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("vehicle_type", sa.String(40), nullable=False, server_default="bicycle"),
            sa.Column("vehicle_number", sa.String(40), nullable=True),
            sa.Column("license_number", sa.String(60), nullable=True),
            sa.Column("verification_doc_path", sa.String(300), nullable=True),
            sa.Column("approval_status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("current_lat", sa.Float(), nullable=False, server_default="12.9910"),
            sa.Column("current_lng", sa.Float(), nullable=False, server_default="80.2325"),
            sa.Column("total_deliveries", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_earnings", sa.Float(), nullable=False, server_default="0"),
            sa.Column("reviewed_by_admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("food_images"):
        op.create_table(
            "food_images",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False),
            sa.Column("file_path", sa.String(300), nullable=False),
            sa.Column("mime_type", sa.String(80), nullable=False),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("food_inventory"):
        op.create_table(
            "food_inventory",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("available_quantity", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("carts"):
        op.create_table(
            "carts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("cart_items"):
        op.create_table(
            "cart_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("cart_id", sa.Integer(), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=True),
            sa.Column("surplus_item_id", sa.Integer(), sa.ForeignKey("surplus_items.id"), nullable=True),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("unit_price", sa.Float(), nullable=False),
        )
    if not _has_table("surplus_reservations"):
        op.create_table(
            "surplus_reservations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("surplus_item_id", sa.Integer(), sa.ForeignKey("surplus_items.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="reserved"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("coupon_redemptions"):
        op.create_table(
            "coupon_redemptions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("coupon_id", sa.Integer(), sa.ForeignKey("coupons.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("redeemed_points", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(20), nullable=False, server_default="unlocked"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("order_status_history"):
        op.create_table(
            "order_status_history",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
            sa.Column("from_status", sa.String(40), nullable=True),
            sa.Column("to_status", sa.String(40), nullable=False),
            sa.Column("changed_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("notes", sa.String(250), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("payments"):
        op.create_table(
            "payments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("group_order_id", sa.Integer(), sa.ForeignKey("group_orders.id"), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("gateway", sa.String(40), nullable=False, server_default="razorpay_sandbox"),
            sa.Column("gateway_order_id", sa.String(100), nullable=False, unique=True),
            sa.Column("gateway_payment_id", sa.String(100), nullable=True),
            sa.Column("gateway_signature", sa.String(256), nullable=True),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
            sa.Column("status", sa.String(30), nullable=False, server_default="created"),
            sa.Column("is_sandbox", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("webhook_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("idempotency_key", sa.String(80), nullable=True, unique=True),
            sa.Column("failure_reason", sa.String(250), nullable=True),
            sa.Column("platform_fee", sa.Float(), nullable=False, server_default="0"),
            sa.Column("restaurant_settlement_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("settlement_status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("refunds"):
        op.create_table(
            "refunds",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("payment_id", sa.Integer(), sa.ForeignKey("payments.id"), nullable=False),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("reason", sa.String(250), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("gateway_refund_id", sa.String(100), nullable=True),
            sa.Column("processed_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("delivery_assignments"):
        op.create_table(
            "delivery_assignments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("delivery_partner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="assigned"),
            sa.Column("pickup_address", sa.String(250), nullable=False),
            sa.Column("drop_address", sa.String(250), nullable=False),
            sa.Column("pickup_lat", sa.Float(), nullable=False, server_default="12.9902"),
            sa.Column("pickup_lng", sa.Float(), nullable=False, server_default="80.2310"),
            sa.Column("drop_lat", sa.Float(), nullable=False, server_default="12.9915"),
            sa.Column("drop_lng", sa.Float(), nullable=False, server_default="80.2337"),
            sa.Column("rider_earning", sa.Float(), nullable=False, server_default="28"),
            sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("picked_up_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("qr_tokens"):
        op.create_table(
            "qr_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
            sa.Column("token_hint", sa.String(30), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("verified_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("community_post_likes"):
        op.create_table(
            "community_post_likes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("community_posts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("post_id", "user_id", name="uq_post_user_like"),
        )
    if not _has_table("community_comments"):
        op.create_table(
            "community_comments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("community_posts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("content_reports"):
        op.create_table(
            "content_reports",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("reporter_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("community_posts.id"), nullable=True),
            sa.Column("review_id", sa.Integer(), sa.ForeignKey("reviews.id"), nullable=True),
            sa.Column("reason", sa.String(250), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="open"),
            sa.Column("reviewed_by_admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("referrals"):
        op.create_table(
            "referrals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("referrer_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("referred_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
            sa.Column("referral_code", sa.String(30), nullable=False),
            sa.Column("reward_points", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("status", sa.String(20), nullable=False, server_default="credited"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("notifications"):
        op.create_table(
            "notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(140), nullable=False),
            sa.Column("message", sa.String(300), nullable=False),
            sa.Column("category", sa.String(40), nullable=False, server_default="general"),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("link", sa.String(150), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("audit_logs"):
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("resource_type", sa.String(60), nullable=False),
            sa.Column("resource_id", sa.String(60), nullable=True),
            sa.Column("ip_address", sa.String(64), nullable=True),
            sa.Column("details", sa.Text(), nullable=False, server_default=""),
            sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("forecast_records"):
        op.create_table(
            "forecast_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("college_id", sa.Integer(), sa.ForeignKey("colleges.id"), nullable=True),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurants.id"), nullable=True),
            sa.Column("model_name", sa.String(80), nullable=False),
            sa.Column("mae", sa.Float(), nullable=False),
            sa.Column("rmse", sa.Float(), nullable=False),
            sa.Column("train_samples", sa.Integer(), nullable=False),
            sa.Column("test_samples", sa.Integer(), nullable=False),
            sa.Column("forecast_payload_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_table("system_settings"):
        op.create_table(
            "system_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(80), nullable=False, unique=True),
            sa.Column("value", sa.String(250), nullable=False),
            sa.Column("description", sa.String(250), nullable=False, server_default=""),
            sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    for table in [
        "system_settings",
        "forecast_records",
        "audit_logs",
        "notifications",
        "referrals",
        "content_reports",
        "community_comments",
        "community_post_likes",
        "qr_tokens",
        "delivery_assignments",
        "refunds",
        "payments",
        "order_status_history",
        "coupon_redemptions",
        "surplus_reservations",
        "cart_items",
        "carts",
        "food_inventory",
        "food_images",
        "delivery_partner_profiles",
        "restaurant_verifications",
        "otp_verifications",
        "refresh_tokens",
        "role_permissions",
        "permissions",
        "roles",
        "food_categories",
    ]:
        if _has_table(table):
            op.drop_table(table)
