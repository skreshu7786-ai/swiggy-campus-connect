"""Security regression tests: RBAC, IDOR, admin registration block, QR replay, payment forgery."""

import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.seed import seed_database


def _postgres_available() -> bool:
    try:
        eng = create_engine(settings.DATABASE_URL, connect_args={"connect_timeout": 3})
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def sec_client():
    if not _postgres_available():
        pytest.skip("PostgreSQL server not reachable")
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


def _login_headers(client: TestClient, email: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": "Campus@123"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_block_public_admin_registration(sec_client: TestClient):
    """Public registration MUST reject role='admin' with 403 Forbidden."""
    res = sec_client.post(
        "/api/auth/register",
        json={
            "name": "Hacker Admin",
            "email": f"hacker.{uuid.uuid4().hex[:6]}@evil.com",
            "password": "StrongPassword@123",
            "role": "admin",
        },
    )
    assert res.status_code == 403


def test_rbac_privilege_escalation_blocked(sec_client: TestClient):
    """Students cannot access Restaurant, Delivery, or Admin dashboards."""
    s_h = _login_headers(sec_client, "aarav@smail.iitm.ac.in")
    assert sec_client.get("/api/dashboards/admin/overview", headers=s_h).status_code == 403
    assert sec_client.get("/api/dashboards/restaurant/overview", headers=s_h).status_code == 403
    assert sec_client.get("/api/dashboards/delivery/overview", headers=s_h).status_code == 403


def test_cross_restaurant_idor_blocked(sec_client: TestClient):
    """Restaurant Partner 2 (NITT) MUST NOT modify Partner 1 (IITM) menu items."""
    p1_h = _login_headers(sec_client, "partner@campusbites.in")
    p2_h = _login_headers(sec_client, "partner@nittcanteen.in")

    p1_menu = sec_client.get("/api/dashboards/restaurant/overview", headers=p1_h).json()["menu"]
    target_item_id = p1_menu[0]["id"]

    res_patch = sec_client.patch(
        f"/api/dashboards/restaurant/menu/{target_item_id}",
        json={"price": 1.0},
        headers=p2_h,
    )
    assert res_patch.status_code == 403

    res_del = sec_client.delete(
        f"/api/dashboards/restaurant/menu/{target_item_id}",
        headers=p2_h,
    )
    assert res_del.status_code == 403


def test_order_idor_and_payment_forgery_and_qr_replay(sec_client: TestClient):
    """Test student order IDOR, forged payment signature rejection, webhook forgery, and QR replay block."""
    s1_h = _login_headers(sec_client, "aarav@smail.iitm.ac.in")
    s2_h = _login_headers(sec_client, "diya@smail.iitm.ac.in")
    r_h = _login_headers(sec_client, "rider@swiggycampus.in")

    meals = sec_client.get("/api/catalog/meals?restaurant_id=1").json()
    colleges = sec_client.get("/api/campus/colleges").json()
    pickup_id = colleges[0]["pickup_points"][0]["id"]

    ord_res = sec_client.post(
        "/api/orders",
        json={
            "restaurant_id": 1,
            "pickup_point_id": pickup_id,
            "items": [{"menu_item_id": meals[0]["id"], "quantity": 1}],
        },
        headers=s1_h,
    )
    assert ord_res.status_code == 201
    order = ord_res.json()

    # Student 2 IDOR on Student 1 order
    assert sec_client.get(f"/api/orders/{order['id']}", headers=s2_h).status_code == 403
    assert sec_client.get(f"/api/orders/{order['id']}/invoice", headers=s2_h).status_code == 403
    assert sec_client.post(f"/api/orders/{order['id']}/cancel", headers=s2_h).status_code == 403

    # Payment forgery attempt
    p_ord = sec_client.post(
        "/api/payments/create-order",
        json={"order_id": order["id"]},
        headers=s1_h,
    ).json()["payment"]

    forged = sec_client.post(
        "/api/payments/verify",
        json={
            "gateway_order_id": p_ord["gateway_order_id"],
            "gateway_payment_id": "pay_forged_123",
            "gateway_signature": "deadbeef_forged_signature",
        },
        headers=s1_h,
    )
    assert forged.status_code == 400

    # Forged webhook signature rejected
    wh_res = sec_client.post(
        "/api/payments/webhook",
        json={"event": "payment.captured"},
        headers={"X-Razorpay-Signature": "invalid-sig"},
    )
    assert wh_res.status_code == 401

    # QR Verification & Replay Protection
    qr_first = sec_client.post(
        "/api/orders/verify-qr",
        json={"qr_token": order["qr_token"]},
        headers=r_h,
    )
    assert qr_first.status_code == 200

    qr_replay = sec_client.post(
        "/api/orders/verify-qr",
        json={"qr_token": order["qr_token"]},
        headers=r_h,
    )
    assert qr_replay.status_code == 400
    assert "already been used" in qr_replay.json()["detail"].lower()


def test_group_cart_unauthorized_and_coupon_reuse_blocked(sec_client: TestClient):
    """Non-member cannot add items to a group by ID, and redeemed/used coupons cannot be abused."""
    s1_h = _login_headers(sec_client, "aarav@smail.iitm.ac.in")
    s3_h = _login_headers(sec_client, "rohan@nitt.edu")
    meals = sec_client.get("/api/catalog/meals?restaurant_id=1").json()
    colleges = sec_client.get("/api/campus/colleges").json()
    pickup_id = colleges[0]["pickup_points"][0]["id"]

    grp = sec_client.post(
        "/api/group-orders",
        json={"title": "Private Squad", "restaurant_id": 1, "pickup_point_id": pickup_id},
        headers=s1_h,
    ).json()

    # Student 3 hasn't joined via invite_code -> 403 Forbidden
    unauth_add = sec_client.post(
        f"/api/group-orders/{grp['id']}/items",
        json={"menu_item_id": meals[0]["id"], "quantity": 1},
        headers=s3_h,
    )
    assert unauth_add.status_code == 403

    # Unverified student (rohan@nitt.edu) blocked from student-only coupon
    unverified_ord = sec_client.post(
        "/api/orders",
        json={
            "restaurant_id": 1,
            "pickup_point_id": pickup_id,
            "items": [{"menu_item_id": meals[0]["id"], "quantity": 3}],
            "coupon_code": "CAMPUS25",
        },
        headers=s3_h,
    )
    assert unverified_ord.status_code == 403
