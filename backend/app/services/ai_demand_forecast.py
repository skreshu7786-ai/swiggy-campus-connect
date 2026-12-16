"""AI Campus Demand Prediction Engine with Scikit-learn Ridge Regression & Held-out Evaluation."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sqlalchemy.orm import Session

from app.models import ForecastRecord, MenuItem, Order, OrderItem, Restaurant


def _day_features(day_idx: int, dt: datetime) -> list[float]:
    weekday = dt.weekday()
    is_weekend = 1.0 if weekday in (4, 5, 6) else 0.0
    sin_dow = float(np.sin(2 * np.pi * weekday / 7.0))
    cos_dow = float(np.cos(2 * np.pi * weekday / 7.0))
    return [float(day_idx), is_weekend, sin_dow, cos_dow]


def predict_campus_demand(
    db: Session,
    college_id: int | None = None,
    restaurant_id: int | None = None,
    persist_record: bool = False,
) -> dict:
    """Train Ridge regression on historical orders, evaluate on held-out days, and forecast 7 days."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=45)

    order_q = db.query(Order).filter(
        Order.created_at >= cutoff,
        Order.status.notin_(["cancelled", "refunded"]),
    )
    if college_id:
        order_q = order_q.filter(Order.college_id == college_id)
    if restaurant_id:
        order_q = order_q.filter(Order.restaurant_id == restaurant_id)

    orders = order_q.all()

    daily_counts: dict[str, int] = defaultdict(int)
    daily_dates: dict[str, datetime] = {}
    hourly_counts: dict[int, int] = defaultdict(int)

    for order in orders:
        day_key = order.created_at.strftime("%Y-%m-%d")
        daily_counts[day_key] += 1
        daily_dates[day_key] = order.created_at
        hourly_counts[order.created_at.hour] += 1

    sorted_days = sorted(daily_counts.keys())
    counts_series = [daily_counts[d] for d in sorted_days]

    model_name = "RidgeRegression(day_index, weekend, cyclic_dow)"
    mae = 0.0
    rmse = 0.0
    train_samples = 0
    test_samples = 0
    eval_status = "insufficient_history"

    if len(sorted_days) >= 5:
        X = np.array([_day_features(idx, daily_dates[d]) for idx, d in enumerate(sorted_days)])
        y = np.array(counts_series, dtype=float)

        split_idx = max(int(len(sorted_days) * 0.75), 3)
        if split_idx < len(sorted_days):
            X_train, X_test = X[:split_idx], X[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            eval_model = Ridge(alpha=1.0)
            eval_model.fit(X_train, y_train)
            preds_test = np.maximum(eval_model.predict(X_test), 0.0)
            mae = round(float(mean_absolute_error(y_test, preds_test)), 2)
            rmse = round(float(root_mean_squared_error(y_test, preds_test)), 2)
            train_samples = int(len(y_train))
            test_samples = int(len(y_test))
            eval_status = "evaluated_on_held_out_days"

        full_model = Ridge(alpha=1.0)
        full_model.fit(X, y)
    elif len(sorted_days) >= 2:
        X = np.array([_day_features(idx, daily_dates[d]) for idx, d in enumerate(sorted_days)])
        y = np.array(counts_series, dtype=float)
        full_model = Ridge(alpha=1.0)
        full_model.fit(X, y)
        preds_in = np.maximum(full_model.predict(X), 0.0)
        mae = round(float(mean_absolute_error(y, preds_in)), 2)
        rmse = round(float(root_mean_squared_error(y, preds_in)), 2)
        train_samples = int(len(y))
        test_samples = 0
        eval_status = "in_sample_only_few_days"
    else:
        full_model = None
        train_samples = len(sorted_days)

    base_idx = len(sorted_days)
    fallback_mean = float(np.mean(counts_series)) if counts_series else 3.0
    forecast_days = []
    for offset in range(1, 8):
        target_dt = now + timedelta(days=offset)
        pred_date = target_dt.strftime("%a %d %b")
        if full_model is not None:
            feat = np.array([_day_features(base_idx + offset - 1, target_dt)])
            raw_pred = float(full_model.predict(feat)[0])
        else:
            weekend_factor = 1.15 if target_dt.weekday() in (4, 5, 6) else 1.0
            raw_pred = fallback_mean * weekend_factor
        predicted_orders = max(int(round(raw_pred)), 1)
        forecast_days.append(
            {
                "date": pred_date,
                "predicted_orders": predicted_orders,
                "confidence": "High" if test_samples >= 3 and mae <= 3.0 else ("Medium" if len(sorted_days) >= 5 else "Low (Sparse Data)"),
            }
        )

    slot_buckets = [
        ("Breakfast (7-10 AM)", [7, 8, 9, 10]),
        ("Lunch Peak (12-2 PM)", [11, 12, 13, 14]),
        ("Evening Snacks (4-6 PM)", [15, 16, 17, 18]),
        ("Dinner Rush (7-10 PM)", [19, 20, 21, 22]),
        ("Late Night Study (11 PM-1 AM)", [23, 0, 1]),
    ]
    peak_periods = []
    total_obs = max(sum(hourly_counts.values()), 1)
    for label, hrs in slot_buckets:
        obs = sum(hourly_counts.get(h, 0) for h in hrs)
        share_pct = round((obs / total_obs) * 100, 1)
        expected_next_day = max(int(round((obs / max(len(sorted_days), 1)) * 1.1)), 1) if obs > 0 else 0
        peak_periods.append(
            {
                "period": label,
                "historical_orders": obs,
                "share_percent": share_pct,
                "predicted_tomorrow": expected_next_day,
            }
        )

    item_q = (
        db.query(OrderItem, MenuItem, Restaurant)
        .join(Order, Order.id == OrderItem.order_id)
        .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .filter(Order.status.notin_(["cancelled", "refunded"]))
    )
    if college_id:
        item_q = item_q.filter(Order.college_id == college_id)
    if restaurant_id:
        item_q = item_q.filter(Order.restaurant_id == restaurant_id)

    item_totals: dict[int, dict] = {}
    days_span = max(len(sorted_days), 1)
    for oi, mi, rest in item_q.all():
        entry = item_totals.setdefault(
            mi.id,
            {
                "menu_item_id": mi.id,
                "item_name": mi.name,
                "restaurant_name": rest.name,
                "meal_slot": mi.meal_slot,
                "historical_qty": 0,
            },
        )
        entry["historical_qty"] += oi.quantity

    popular_predictions = []
    for entry in sorted(
        item_totals.values(), key=lambda x: x["historical_qty"], reverse=True
    )[:6]:
        avg_daily = entry["historical_qty"] / days_span
        recommended_prep = max(int(np.ceil(avg_daily * 1.15)) + 1, 2)
        popular_predictions.append(
            {
                **entry,
                "recommended_daily_prep": recommended_prep,
                "waste_risk": "Low" if entry["historical_qty"] >= 5 else "Moderate — list surplus after peak slot",
            }
        )

    insights = [
        "Consolidate hostel orders into 15-min batch drops during Lunch (12-2 PM) and Dinner (8-10 PM).",
        "Pre-prep top 3 high-velocity budget bowls 20 mins ahead of peak slots to cut wait time.",
        "List unsold lunch items on the Surplus Marketplace by 2:30 PM (pending safety check) to reduce waste.",
    ]

    result = {
        "total_historical_orders": len(orders),
        "observed_days": len(sorted_days),
        "avg_daily_orders": round(len(orders) / max(len(sorted_days), 1), 1),
        "evaluation_metrics": {
            "model_name": model_name,
            "status": eval_status,
            "train_days": train_samples,
            "held_out_test_days": test_samples,
            "mae_orders_per_day": mae,
            "rmse_orders_per_day": rmse,
        },
        "forecast_next_7_days": forecast_days,
        "peak_periods": peak_periods,
        "popular_meal_predictions": popular_predictions,
        "waste_reduction_insights": insights,
    }

    if persist_record:
        db.add(
            ForecastRecord(
                college_id=college_id,
                restaurant_id=restaurant_id,
                model_name=model_name,
                mae=mae,
                rmse=rmse,
                train_samples=train_samples,
                test_samples=test_samples,
                forecast_payload_json=json.dumps(forecast_days),
            )
        )
        db.commit()

    return result
