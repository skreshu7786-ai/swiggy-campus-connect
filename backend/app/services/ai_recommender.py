"""AI-Powered Food Recommendation System grounded in actual menu prices and availability."""

from datetime import datetime, timedelta, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.models import MenuItem, Order, OrderItem, Restaurant, User


def _current_ist_slot() -> str:
    ist_hour = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).hour
    if 6 <= ist_hour < 11:
        return "breakfast"
    if 11 <= ist_hour < 16:
        return "lunch"
    if 16 <= ist_hour < 19:
        return "snacks"
    if 19 <= ist_hour < 23:
        return "dinner"
    return "late_night"


def recommend_meals(
    db: Session,
    user: User | None = None,
    college_id: int | None = None,
    max_budget: float | None = None,
    dietary_preference: str | None = None,
    meal_slot: str | None = None,
    limit: int = 8,
) -> dict:
    """Rank available menu items using TF-IDF preference similarity, budget fit, time slot, and popularity."""
    target_college = college_id or (user.college_id if user else None)
    diet = dietary_preference or (user.dietary_preference if user else "all")
    budget_cap = max_budget or (user.daily_budget if user else 150.0)
    active_slot = meal_slot or _current_ist_slot()

    query = (
        db.query(MenuItem, Restaurant)
        .join(Restaurant, MenuItem.restaurant_id == Restaurant.id)
        .filter(
            MenuItem.is_available.is_(True),
            MenuItem.is_deleted.is_(False),
            Restaurant.is_open.is_(True),
            Restaurant.is_deleted.is_(False),
            Restaurant.approval_status == "approved",
        )
    )
    if target_college:
        query = query.filter(Restaurant.college_id == target_college)
    if diet == "veg":
        query = query.filter(MenuItem.is_veg.is_(True))
    elif diet == "non_veg":
        query = query.filter(MenuItem.is_veg.is_(False))
    if meal_slot:
        query = query.filter(MenuItem.meal_slot == meal_slot)
    if max_budget:
        query = query.filter(MenuItem.price <= max_budget)

    rows = query.all()
    if not rows:
        return {
            "recommendations": [],
            "budget_cap": budget_cap,
            "dietary_filter": diet,
            "active_meal_slot": active_slot,
            "personalization_mode": "no_matching_items",
        }

    history_texts: list[str] = []
    ordered_item_ids: set[int] = set()
    if user:
        past_items = (
            db.query(MenuItem)
            .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
            .join(Order, Order.id == OrderItem.order_id)
            .filter(Order.user_id == user.id, Order.status.notin_(["cancelled", "refunded"]))
            .all()
        )
        for pi in past_items:
            ordered_item_ids.add(pi.id)
            history_texts.append(f"{pi.name} {pi.category} {pi.meal_slot} {pi.tags}")

    corpus = [
        f"{item.name} {item.category} {item.meal_slot} {item.tags} {item.description} {rest.cuisine}"
        for item, rest in rows
    ]

    similarity_scores = [0.5] * len(rows)
    if history_texts and corpus:
        profile_doc = " ".join(history_texts)
        vectorizer = TfidfVectorizer(stop_words="english")
        matrix = vectorizer.fit_transform([profile_doc] + corpus)
        sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
        similarity_scores = sims.tolist()

    max_orders = max((item.order_count for item, _ in rows), default=1) or 1

    scored: list[tuple[float, MenuItem, Restaurant, list[str]]] = []
    for idx, (item, rest) in enumerate(rows):
        reasons: list[str] = []
        if item.price <= budget_cap * 0.65:
            budget_score = 1.0
            reasons.append(f"Great value at ₹{int(item.price)}")
        elif item.price <= budget_cap:
            budget_score = 0.75
            reasons.append(f"Within ₹{int(budget_cap)} budget")
        else:
            budget_score = 0.2

        pop_score = item.order_count / max_orders
        if pop_score >= 0.7:
            reasons.append("Campus bestseller")

        rating_score = min(rest.rating / 5.0, 1.0)
        sim_score = float(similarity_scores[idx])
        slot_bonus = 0.1 if item.meal_slot == active_slot else 0.0
        if item.meal_slot == active_slot:
            reasons.append(f"Great for {active_slot.replace('_', ' ')}")
        if history_texts and sim_score > 0.15:
            reasons.append("Matches your past orders")
        if item.is_student_special:
            reasons.append("Student exclusive deal")
        if item.id in ordered_item_ids:
            reasons.append("Ordered previously")
        if not reasons:
            reasons.append(f"Top rated at {rest.name}")

        total_score = min(
            0.32 * budget_score
            + 0.28 * sim_score
            + 0.20 * pop_score
            + 0.15 * rating_score
            + slot_bonus,
            1.0,
        )
        scored.append((round(total_score, 4), item, rest, reasons[:3]))

    scored.sort(key=lambda x: x[0], reverse=True)

    recommendations = [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "category": item.category,
            "meal_slot": item.meal_slot,
            "price": item.price,
            "original_price": item.original_price,
            "is_veg": item.is_veg,
            "is_student_special": item.is_student_special,
            "calories": item.calories,
            "restaurant_id": rest.id,
            "restaurant_name": rest.name,
            "restaurant_rating": rest.rating,
            "delivery_fee": rest.delivery_fee,
            "avg_prep_mins": rest.avg_prep_mins,
            "match_score": round(score * 100, 1),
            "reasons": reasons,
        }
        for score, item, rest, reasons in scored[:limit]
    ]

    return {
        "recommendations": recommendations,
        "budget_cap": budget_cap,
        "dietary_filter": diet,
        "active_meal_slot": active_slot,
        "personalization_mode": "tfidf_order_history" if history_texts else "popularity_budget_fallback",
    }
