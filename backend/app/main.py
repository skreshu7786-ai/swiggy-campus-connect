"""Swiggy Campus Connect FastAPI entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.routers import ai, auth, campus, catalog, dashboards, group_orders, orders, payments, rewards
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure upload directories exist and initialize idempotent development seed data."""
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-Powered Affordable Food Ordering and Campus Community Ecosystem",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
app.mount("/api/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(auth.router)
app.include_router(campus.router)
app.include_router(catalog.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(group_orders.router)
app.include_router(rewards.router)
app.include_router(ai.router)
app.include_router(dashboards.router)


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    """Health endpoint verifying API availability and live PostgreSQL connectivity."""
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": "postgresql",
        "payment_mode": "sandbox" if not settings.is_razorpay_live_configured else "live",
    }
