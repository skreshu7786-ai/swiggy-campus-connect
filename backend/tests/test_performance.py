"""Concurrency, stock-race safety, and multi-user load performance tests."""

from concurrent.futures import ThreadPoolExecutor
import statistics
import time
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


def test_concurrent_surplus_stock_race_and_throughput():
    """Verify row-level locking prevents surplus overselling & measure concurrent API latency."""
    if not _postgres_available():
        pytest.skip("PostgreSQL server not reachable")

    engine = create_engine(
        settings.DATABASE_URL,
        pool_size=15,
        max_overflow=15,
        connect_args={"connect_timeout": 5},
    )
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
    try:
        with TestClient(app) as client:
            partner_tok = client.post(
                "/api/auth/login",
                json={"email": "partner@campusbites.in", "password": "Campus@123"},
            ).json()["access_token"]
            admin_tok = client.post(
                "/api/auth/login",
                json={"email": "admin@swiggycampus.in", "password": "Campus@123"},
            ).json()["access_token"]
            stu_tok = client.post(
                "/api/auth/login",
                json={"email": "aarav@smail.iitm.ac.in", "password": "Campus@123"},
            ).json()["access_token"]

            p_h = {"Authorization": f"Bearer {partner_tok}"}
            a_h = {"Authorization": f"Bearer {admin_tok}"}
            s_h = {"Authorization": f"Bearer {stu_tok}"}

            # Create surplus batch with strictly 2 units
            s_res = client.post(
                "/api/dashboards/restaurant/surplus",
                json={
                    "title": f"Race Test Batch {uuid.uuid4().hex[:4]}",
                    "original_price": 100,
                    "discounted_price": 45,
                    "quantity_available": 2,
                    "hours_until_expiry": 2,
                },
                headers=p_h,
            )
            assert s_res.status_code == 201
            surplus = s_res.json()

            app_res = client.post(
                f"/api/dashboards/admin/surplus/{surplus['id']}/safety",
                json={"safety_status": "approved", "safety_notes": "Verified safe"},
                headers=a_h,
            )
            assert app_res.status_code == 200, app_res.text
            pickup_id = client.get("/api/campus/colleges").json()[0]["pickup_points"][0]["id"]

            def attempt_buy(_idx: int) -> tuple[int, str]:
                with TestClient(app) as c:
                    res = c.post(
                        "/api/orders",
                        json={
                            "restaurant_id": surplus["restaurant_id"],
                            "pickup_point_id": pickup_id,
                            "items": [{"surplus_item_id": surplus["id"], "quantity": 1}],
                            "order_type": "surplus",
                        },
                        headers=s_h,
                    )
                    return res.status_code, res.text

            with ThreadPoolExecutor(max_workers=6) as pool:
                outcomes = list(pool.map(attempt_buy, range(6)))

            statuses = [s for s, _ in outcomes]
            assert statuses.count(201) == 2, f"Expected 2 wins, got {outcomes}"
            assert statuses.count(400) == 4, f"Expected 4 out-of-stock rejections, got {statuses}"

            # Concurrent read/AI throughput benchmark (30 requests across 10 workers)
            def timed_read(idx: int) -> tuple[int, float]:
                t0 = time.perf_counter()
                if idx % 3 == 0:
                    r = client.get("/api/catalog/meals?college_id=1&max_price=99")
                elif idx % 3 == 1:
                    r = client.get("/api/ai/recommendations?college_id=1&limit=4")
                else:
                    r = client.post("/api/ai/budget-plan", json={"budget": 150, "mode": "daily"})
                return r.status_code, (time.perf_counter() - t0) * 1000.0

            with ThreadPoolExecutor(max_workers=10) as pool:
                results = list(pool.map(timed_read, range(30)))

            codes = [c for c, _ in results]
            latencies = [ms for _, ms in results]
            assert all(c == 200 for c in codes), f"Unexpected failures: {codes}"
            p95 = sorted(latencies)[int(0.95 * len(latencies)) - 1]
            print(
                f"\n[PERF] 30 concurrent requests: 100% HTTP 200 | "
                f"median={statistics.median(latencies):.1f}ms | p95={p95:.1f}ms"
            )
            assert p95 < 5000.0
    finally:
        app.dependency_overrides.clear()
