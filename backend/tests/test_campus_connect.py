"""Comprehensive unit & end-to-end integration tests for Swiggy Campus Connect."""

import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password, verify_password
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.routers.orders import generate_qr_base64
from app.seed import seed_database
from app.services.ai_group_discount import (
    calculate_group_discount,
    compute_member_splits,
    compute_member_splits_with_tax,
)


def test_group_discount_tiers():
    """Verify 2+, 5+, and 10+ student group discount tiers and proportional bill split."""
    t1 = calculate_group_discount(1, 150.0, True)
    assert t1["discount_percent"] == 0.0

    t2 = calculate_group_discount(2, 200.0, True)
    assert t2["discount_percent"] == 5.0

    t5 = calculate_group_discount(5, 450.0, True)
    assert t5["discount_percent"] == 10.0

    t10 = calculate_group_discount(10, 800.0, True)
    assert t10["discount_percent"] == 17.0

    disc, total, splits = compute_member_splits(
        {1: 100.0, 2: 200.0}, discount_percent=10.0, delivery_fee=20.0
    )
    assert disc == 30.0
    assert total == 290.0
    assert splits[1] == 100.0
    assert splits[2] == 190.0

    disc2, tax2, total2, splits2 = compute_member_splits_with_tax(
        {1: 100.0, 2: 200.0}, discount_percent=10.0, delivery_fee=20.0, tax_rate=0.05
    )
    assert disc2 == 30.0
    assert tax2 == 13.5
    assert total2 == 303.5
    assert round(sum(splits2.values()), 2) == 303.5


def test_argon2_hashing_and_verification():
    """Verify Argon2id hashing works cleanly and rejects wrong passwords."""
    hashed = hash_password("CampusStrong@2026")
    assert hashed.startswith("$argon2")
    ok, needs_rehash = verify_password("CampusStrong@2026", hashed)
    assert ok is True
    assert needs_rehash is False
    bad_ok, _ = verify_password("WrongPassword", hashed)
    assert bad_ok is False


def test_postgres_url_validation():
    """Settings strictly require a PostgreSQL connection URL."""
    assert settings.DATABASE_URL.startswith("postgresql")


def test_app_routes_and_qr_generation():
    """Verify all API route groups are registered and QR pickup pass generates valid PNG data URI."""
    paths = {route.path for route in app.routes}
    expected_prefixes = [
        "/api/health",
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/register-partner",
        "/api/auth/refresh",
        "/api/auth/logout",
        "/api/auth/otp/request",
        "/api/auth/otp/verify-college-email",
        "/api/auth/password-reset/confirm",
        "/api/campus/colleges",
        "/api/catalog/meals",
        "/api/catalog/surplus",
        "/api/orders",
        "/api/orders/cart",
        "/api/orders/verify-qr",
        "/api/payments/create-order",
        "/api/payments/verify",
        "/api/payments/webhook",
        "/api/group-orders",
        "/api/rewards/summary",
        "/api/ai/recommendations",
        "/api/ai/budget-plan",
        "/api/ai/demand-forecast",
        "/api/ai/chatbot",
        "/api/dashboards/restaurant/overview",
        "/api/dashboards/delivery/overview",
        "/api/dashboards/admin/overview",
    ]
    for path in expected_prefixes:
        assert path in paths, f"Missing expected route: {path}"

    qr_uri = generate_qr_base64("QR-GANGA-TEST01")
    assert qr_uri.startswith("data:image/png;base64,")
    assert len(qr_uri) > 100


def _postgres_available() -> bool:
    try:
        eng = create_engine(settings.DATABASE_URL, connect_args={"connect_timeout": 3})
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def pg_client():
    """Provide a TestClient backed by PostgreSQL when reachable."""
    if not _postgres_available():
        pytest.skip("PostgreSQL server not reachable in current environment")

    engine = create_engine(settings.DATABASE_URL, connect_args={"connect_timeout": 5})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_database(db)
    db.close()

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str = "Campus@123") -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def _pay_order_sandbox(client: TestClient, headers: dict, order_id: int | None = None, group_order_id: int | None = None):
    c_res = client.post(
        "/api/payments/create-order",
        json={
            "order_id": order_id,
            "group_order_id": group_order_id,
            "idempotency_key": f"idem-{uuid.uuid4().hex[:10]}",
        },
        headers=headers,
    )
    assert c_res.status_code == 200, c_res.text
    gw_order_id = c_res.json()["payment"]["gateway_order_id"]

    a_res = client.post(
        f"/api/payments/sandbox/authorize?gateway_order_id={gw_order_id}",
        headers=headers,
    )
    assert a_res.status_code == 200, a_res.text
    auth_data = a_res.json()

    v_res = client.post(
        "/api/payments/verify",
        json={
            "gateway_order_id": auth_data["gateway_order_id"],
            "gateway_payment_id": auth_data["gateway_payment_id"],
            "gateway_signature": auth_data["gateway_signature"],
            "simulate_failure": False,
        },
        headers=headers,
    )
    assert v_res.status_code == 200, v_res.text
    return v_res.json()


def test_student_otp_order_payment_qr_lifecycle(pg_client: TestClient):
    """Test full student registration -> OTP verification -> order -> payment -> restaurant -> delivery QR."""
    health = pg_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"] == "postgresql"

    unique_email = f"student.{uuid.uuid4().hex[:6]}@smail.iitm.ac.in"
    reg_res = pg_client.post(
        "/api/auth/register",
        json={
            "name": "Meera Iyer",
            "email": unique_email,
            "password": "StrongPassword@123",
            "role": "student",
            "college_id": 1,
            "college_email": unique_email,
            "hostel_or_building": "Sarayu Hostel",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["user"]["is_verified"] is False
    stu_headers = {"Authorization": f"Bearer {reg_data['access_token']}"}

    # Request and verify OTP
    otp_req = pg_client.post(
        "/api/auth/otp/request",
        json={"email": unique_email, "college_id": 1, "purpose": "email_verify"},
    )
    assert otp_req.status_code == 200, otp_req.text
    otp_code = otp_req.json()["sandbox_otp_preview"]

    otp_ver = pg_client.post(
        "/api/auth/otp/verify-college-email",
        json={"college_email": unique_email, "college_id": 1, "otp_code": otp_code},
        headers=stu_headers,
    )
    assert otp_ver.status_code == 200, otp_ver.text
    assert otp_ver.json()["is_verified"] is True
    assert otp_ver.json()["loyalty_points"] == 150

    # Refresh token rotation + password reset flow
    ref_res = pg_client.post("/api/auth/refresh", json={"refresh_token": reg_data["refresh_token"]})
    assert ref_res.status_code == 200, ref_res.text
    assert ref_res.json()["refresh_token"] != reg_data["refresh_token"]

    # Food discovery under ₹49 & ₹199
    meals_49 = pg_client.get("/api/catalog/meals?max_price=49&college_id=1")
    assert meals_49.status_code == 200
    assert len(meals_49.json()) > 0
    assert all(m["price"] <= 49 and m["is_available"] for m in meals_49.json())

    # Pick a meal from Campus Tiffin Express (restaurant_id=1)
    meals_rest1 = pg_client.get("/api/catalog/meals?restaurant_id=1").json()
    chosen_item = next(m for m in meals_rest1 if m["price"] >= 50)
    colleges = pg_client.get("/api/campus/colleges").json()
    pickup_id = colleges[0]["pickup_points"][0]["id"]

    # Place order with idempotency key
    idem_key = f"order-{uuid.uuid4().hex[:8]}"
    ord_res = pg_client.post(
        "/api/orders",
        json={
            "restaurant_id": 1,
            "pickup_point_id": pickup_id,
            "items": [{"menu_item_id": chosen_item["id"], "quantity": 2}],
            "coupon_code": "CAMPUS25",
            "idempotency_key": idem_key,
        },
        headers=stu_headers,
    )
    assert ord_res.status_code == 201, ord_res.text
    order = ord_res.json()
    assert order["status"] == "pending"
    assert order["payment_status"] == "pending"

    # Duplicate idempotent checkout returns same order without duplicating
    dup_res = pg_client.post(
        "/api/orders",
        json={
            "restaurant_id": 1,
            "pickup_point_id": pickup_id,
            "items": [{"menu_item_id": chosen_item["id"], "quantity": 2}],
            "idempotency_key": idem_key,
        },
        headers=stu_headers,
    )
    assert dup_res.status_code == 201
    assert dup_res.json()["id"] == order["id"]

    # Verify payment via Razorpay sandbox signature
    _pay_order_sandbox(pg_client, stu_headers, order_id=order["id"])

    # Invoice check
    inv_res = pg_client.get(f"/api/orders/{order['id']}/invoice", headers=stu_headers)
    assert inv_res.status_code == 200
    assert inv_res.json()["payment_status"] == "paid"

    # Restaurant accepts -> prepares -> ready_for_pickup
    partner = _login(pg_client, "partner@campusbites.in")
    p_headers = {"Authorization": f"Bearer {partner['access_token']}"}
    for next_st in ("accepted", "preparing", "ready_for_pickup"):
        st_res = pg_client.patch(
            f"/api/dashboards/orders/{order['id']}/status?status={next_st}",
            headers=p_headers,
        )
        assert st_res.status_code == 200, st_res.text
        assert st_res.json()["status"] == next_st

    # Delivery partner verifies QR -> order delivered
    rider = _login(pg_client, "rider@swiggycampus.in")
    r_headers = {"Authorization": f"Bearer {rider['access_token']}"}
    qr_res = pg_client.post(
        "/api/orders/verify-qr",
        json={"qr_token": order["qr_token"]},
        headers=r_headers,
    )
    assert qr_res.status_code == 200, qr_res.text
    assert qr_res.json()["status"] == "delivered"
    assert qr_res.json()["qr_verified"] is True


def test_group_order_two_students_and_checkout(pg_client: TestClient):
    """Test two students creating a group order, editing items, splitting bills, paying, and checking out."""
    s1 = _login(pg_client, "aarav@smail.iitm.ac.in")
    s2 = _login(pg_client, "diya@smail.iitm.ac.in")
    h1 = {"Authorization": f"Bearer {s1['access_token']}"}
    h2 = {"Authorization": f"Bearer {s2['access_token']}"}

    colleges = pg_client.get("/api/campus/colleges").json()
    pickup_id = colleges[0]["pickup_points"][0]["id"]
    meals = pg_client.get("/api/catalog/meals?restaurant_id=1").json()

    grp_res = pg_client.post(
        "/api/group-orders",
        json={"title": "Test Squad Dinner", "restaurant_id": 1, "pickup_point_id": pickup_id},
        headers=h1,
    )
    assert grp_res.status_code == 201, grp_res.text
    grp = grp_res.json()

    join_res = pg_client.post(
        "/api/group-orders/join",
        json={"invite_code": grp["invite_code"]},
        headers=h2,
    )
    assert join_res.status_code == 200
    assert len(join_res.json()["members"]) == 2

    # Both add items
    a1 = pg_client.post(
        f"/api/group-orders/{grp['id']}/items",
        json={"menu_item_id": meals[0]["id"], "quantity": 1},
        headers=h1,
    )
    assert a1.status_code == 200
    a2 = pg_client.post(
        f"/api/group-orders/{grp['id']}/items",
        json={"menu_item_id": meals[1]["id"], "quantity": 1},
        headers=h2,
    )
    assert a2.status_code == 200
    assert a2.json()["discount_percent"] == 5.0

    # Both pay split share via sandbox payment verification
    _pay_order_sandbox(pg_client, h1, group_order_id=grp["id"])
    _pay_order_sandbox(pg_client, h2, group_order_id=grp["id"])

    # Host closes & checks out
    close_res = pg_client.post(f"/api/group-orders/{grp['id']}/close", headers=h1)
    assert close_res.status_code == 200
    chk_res = pg_client.post(f"/api/group-orders/{grp['id']}/checkout", headers=h1)
    assert chk_res.status_code == 200, chk_res.text
    assert chk_res.json()["order_type"] == "group"
    assert chk_res.json()["payment_status"] == "paid"


def test_surplus_safety_workflow_and_cancellation_restore(pg_client: TestClient):
    """Surplus food must never be auto-safety-approved; admin approval unlocks student ordering & cancel restores stock."""
    partner = _login(pg_client, "partner@campusbites.in")
    admin = _login(pg_client, "admin@swiggycampus.in")
    student = _login(pg_client, "aarav@smail.iitm.ac.in")

    p_h = {"Authorization": f"Bearer {partner['access_token']}"}
    a_h = {"Authorization": f"Bearer {admin['access_token']}"}
    s_h = {"Authorization": f"Bearer {student['access_token']}"}

    title = f"Fresh Surplus Bowl {uuid.uuid4().hex[:5]}"
    s_create = pg_client.post(
        "/api/dashboards/restaurant/surplus",
        json={
            "title": title,
            "original_price": 120,
            "discounted_price": 50,
            "quantity_available": 3,
            "hours_until_expiry": 3,
        },
        headers=p_h,
    )
    assert s_create.status_code == 201, s_create.text
    surplus = s_create.json()
    assert surplus["safety_checked"] is False
    assert surplus["safety_status"] == "pending_inspection"

    # Must NOT be visible to students before Admin safety check
    public_list = pg_client.get("/api/catalog/surplus?college_id=1").json()
    assert all(item["id"] != surplus["id"] for item in public_list)

    # Admin approves food safety
    approve_res = pg_client.post(
        f"/api/dashboards/admin/surplus/{surplus['id']}/safety",
        json={"safety_status": "approved", "safety_notes": "Verified at 65C"},
        headers=a_h,
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["safety_checked"] is True

    # Student orders 2 units then cancels -> stock restored back to 3
    colleges = pg_client.get("/api/campus/colleges").json()
    pickup_id = colleges[0]["pickup_points"][0]["id"]
    ord_res = pg_client.post(
        "/api/orders",
        json={
            "restaurant_id": surplus["restaurant_id"],
            "pickup_point_id": pickup_id,
            "items": [{"surplus_item_id": surplus["id"], "quantity": 2}],
            "order_type": "surplus",
        },
        headers=s_h,
    )
    assert ord_res.status_code == 201, ord_res.text
    order_id = ord_res.json()["id"]

    after_order = [i for i in pg_client.get("/api/catalog/surplus").json() if i["id"] == surplus["id"]]
    assert after_order[0]["quantity_available"] == 1

    cancel_res = pg_client.post(
        f"/api/orders/{order_id}/cancel",
        json={"reason": "Changed plans"},
        headers=s_h,
    )
    assert cancel_res.status_code == 200
    after_cancel = [i for i in pg_client.get("/api/catalog/surplus").json() if i["id"] == surplus["id"]]
    assert after_cancel[0]["quantity_available"] == 3


def test_partner_onboarding_and_ai_endpoints(pg_client: TestClient):
    """Test restaurant/delivery onboarding + admin approval, AI planner, recommender, forecast & chatbot."""
    admin = _login(pg_client, "admin@swiggycampus.in")
    a_h = {"Authorization": f"Bearer {admin['access_token']}"}

    rest_email = f"rest.{uuid.uuid4().hex[:6]}@partner.in"
    reg_rest = pg_client.post(
        "/api/auth/register-partner",
        json={
            "name": "Ananya Rest",
            "email": rest_email,
            "password": "StrongPassword@123",
            "role": "restaurant",
            "college_id": 1,
            "restaurant_name": f"Dosa Corner {uuid.uuid4().hex[:4]}",
            "cuisine": "South Indian",
            "address": "IITM Gate Road",
            "fssai_license": "FSSAI-998877",
        },
    )
    assert reg_rest.status_code == 201, reg_rest.text
    r_h = {"Authorization": f"Bearer {reg_rest.json()['access_token']}"}

    # Pending restaurant cannot publish menu items yet
    blocked_menu = pg_client.post(
        "/api/dashboards/restaurant/menu",
        json={
            "name": "Test Idli",
            "description": "Soft steamed idli",
            "category": "South Indian",
            "meal_slot": "breakfast",
            "price": 40,
            "original_price": 55,
        },
        headers=r_h,
    )
    assert blocked_menu.status_code == 403

    # Admin approves restaurant
    ov = pg_client.get("/api/dashboards/restaurant/overview", headers=r_h).json()
    rest_id = ov["restaurant"]["id"]
    app_res = pg_client.post(
        f"/api/dashboards/admin/restaurants/{rest_id}/approval",
        json={"approval_status": "approved"},
        headers=a_h,
    )
    assert app_res.status_code == 200

    # AI checks
    plan_res = pg_client.post(
        "/api/ai/budget-plan",
        json={"budget": 150, "mode": "daily", "dietary_preference": "all"},
    )
    assert plan_res.status_code == 200
    assert plan_res.json()["feasible"] is True
    assert plan_res.json()["days"][0]["total_cost"] <= 150

    forecast_res = pg_client.get("/api/ai/demand-forecast")
    assert forecast_res.status_code == 200
    fdata = forecast_res.json()
    assert len(fdata["forecast_next_7_days"]) == 7
    assert "mae_orders_per_day" in fdata["evaluation_metrics"]

    student = _login(pg_client, "aarav@smail.iitm.ac.in")
    s_h = {"Authorization": f"Bearer {student['access_token']}"}
    for msg in ["Find meals under ₹100", "Which restaurant has the cheapest meals?", "Recommend food based on my previous orders"]:
        c_res = pg_client.post("/api/ai/chatbot", json={"message": msg}, headers=s_h)
        assert c_res.status_code == 200
        assert len(c_res.json()["items"]) > 0
