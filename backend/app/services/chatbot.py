"""Campus Food Assistant Chatbot grounded strictly in live PostgreSQL catalog & offers."""

from datetime import datetime, timezone
import re

from sqlalchemy.orm import Session

from app.config import settings
from app.models import College, Coupon, MenuItem, PickupPoint, Restaurant, SurplusItem, User
from app.services.ai_budget_planner import generate_budget_plan
from app.services.ai_recommender import recommend_meals


def handle_chatbot_query(
    db: Session,
    message: str,
    user: User | None = None,
    college_id: int | None = None,
) -> dict:
    """Answer natural-language student food queries using real database records only."""
    text = message.lower().strip()
    target_college_id = college_id or (user.college_id if user else None)

    college = (
        db.query(College).filter(College.id == target_college_id).first()
        if target_college_id
        else db.query(College).first()
    )
    resolved_college_id = college.id if college else None

    price_match = re.search(r"(?:under|below|within|budget|for|₹|rs\.?)\s*(\d{2,4})", text)
    extracted_amount = float(price_match.group(1)) if price_match else None

    veg_only = (
        any(w in text for w in ["veg", "vegetarian", "pure veg"])
        and "non-veg" not in text
        and "non veg" not in text
    )
    non_veg_only = "non-veg" in text or "non veg" in text or "chicken" in text or "egg" in text

    detected_slot = None
    for slot in ("breakfast", "lunch", "dinner", "snacks"):
        if slot in text:
            detected_slot = slot
            break
    if not detected_slot and any(w in text for w in ["night", "midnight", "late", "study"]):
        detected_slot = "late_night"

    # 1. Personalized previous-order recommendation query
    if any(w in text for w in ["previous order", "past order", "history", "recommend", "for me", "my taste"]):
        rec = recommend_meals(
            db=db,
            user=user,
            college_id=resolved_college_id,
            max_budget=extracted_amount,
            dietary_preference="veg" if veg_only else ("non_veg" if non_veg_only else None),
            meal_slot=detected_slot,
            limit=5,
        )
        items = rec["recommendations"]
        if items:
            summary = "; ".join(f"{i['name']} at ₹{int(i['price'])} ({i['restaurant_name']})" for i in items[:3])
            mode_txt = "based on your past orders" if rec["personalization_mode"] == "tfidf_order_history" else "based on top campus value picks"
            return {
                "reply": f"Here are my top recommendations {mode_txt}: {summary}.",
                "intent": "personalized_recommendations",
                "items": items,
                "suggested_route": "/",
                "llm_enabled": bool(settings.LLM_API_KEY.strip()),
            }

    # 2. Cheapest restaurant comparison query
    if any(w in text for w in ["cheapest restaurant", "lowest price", "compare restaurant", "cheapest meals"]):
        rests = (
            db.query(Restaurant)
            .filter(
                Restaurant.college_id == resolved_college_id if resolved_college_id else True,
                Restaurant.is_open.is_(True),
                Restaurant.approval_status == "approved",
                Restaurant.is_deleted.is_(False),
            )
            .all()
        )
        ranked = []
        for r in rests:
            avail = [m for m in r.menu_items if m.is_available and not m.is_deleted]
            if avail:
                avg_p = round(sum(m.price for m in avail) / len(avail), 1)
                min_p = min(m.price for m in avail)
                ranked.append((avg_p, min_p, r, avail))
        ranked.sort(key=lambda x: x[0])
        if ranked:
            top_avg, top_min, top_r, top_items = ranked[0]
            cheapest_items = sorted(top_items, key=lambda x: x.price)[:4]
            return {
                "reply": (
                    f"{top_r.name} currently has the lowest average meal price (₹{top_avg}) "
                    f"with dishes starting at ₹{int(top_min)} and ₹{int(top_r.delivery_fee)} delivery fee."
                ),
                "intent": "restaurant_comparison",
                "items": [
                    {
                        "id": mi.id,
                        "name": mi.name,
                        "price": mi.price,
                        "is_veg": mi.is_veg,
                        "meal_slot": mi.meal_slot,
                        "restaurant_id": top_r.id,
                        "restaurant_name": top_r.name,
                    }
                    for mi in cheapest_items
                ],
                "suggested_route": "/",
            }

    # 3. Daily budget planner query
    if any(w in text for w in ["plan", "daily budget", "full day", "breakfast, lunch", "whole day"]):
        budget = extracted_amount or (user.daily_budget if user else 150.0)
        diet = "veg" if veg_only else ("non_veg" if non_veg_only else "all")
        plan = generate_budget_plan(
            db, budget=budget, mode="daily", college_id=resolved_college_id, dietary_preference=diet
        )
        if plan["days"]:
            day = plan["days"][0]
            meal_lines = ", ".join(
                f"{m['slot']}: {m['name']} (₹{int(m['price'])})" for m in day["meals"]
            )
            reply = (
                f"Here is a ₹{int(budget)} daily meal plan"
                + (f" for {college.short_name}" if college else "")
                + f": {meal_lines}. Total = ₹{int(day['total_cost'])} "
                + f"(₹{int(day['remaining_budget'])} left in your budget)."
            )
        else:
            reply = "I couldn't find enough matching dishes for that budget filter right now."
        return {
            "reply": reply,
            "intent": "budget_plan",
            "items": plan["days"][0]["meals"] if plan["days"] else [],
            "suggested_route": "/budget-planner",
        }

    # 4. Group order intent
    if any(w in text for w in ["group", "friends", "split", "squad", "party"]):
        return {
            "reply": (
                "You can start a Smart Group Order and share an invite code with friends! "
                "Everyone adds their own items to a shared cart, bills split automatically, and you unlock "
                "5% off for 2+ friends, 10% off for 5+ friends, and 15% off for 10+ friends. "
                "Try joining active code HOSTEL5 or create a new squad cart."
            ),
            "intent": "group_order",
            "items": [],
            "suggested_route": "/group-order",
        }

    # 5. Hostel / delivery / pickup points intent
    if any(w in text for w in ["hostel", "deliver", "pickup", "point", "where", "location"]):
        restaurants = (
            db.query(Restaurant)
            .filter(
                Restaurant.college_id == resolved_college_id,
                Restaurant.is_open.is_(True),
                Restaurant.approval_status == "approved",
            )
            .all()
        )
        pickups = (
            db.query(PickupPoint)
            .filter(PickupPoint.college_id == resolved_college_id, PickupPoint.is_active.is_(True))
            .all()
        )
        rest_names = ", ".join(r.name for r in restaurants[:4]) or "No open restaurants"
        pickup_names = ", ".join(p.name for p in pickups[:4]) or "Campus Main Gate"
        return {
            "reply": (
                f"At {college.name if college else 'your campus'}, open partners ({rest_names}) "
                f"deliver to designated pickup zones including: {pickup_names}. "
                f"You will get a QR code pass for instant pickup verification!"
            ),
            "intent": "campus_delivery",
            "items": [],
            "suggested_route": "/orders",
        }

    # 6. Offers / coupons / surplus intent
    if any(w in text for w in ["offer", "coupon", "discount", "promo", "surplus", "waste", "cheap"]):
        now = datetime.now(timezone.utc)
        coupons = (
            db.query(Coupon)
            .filter(Coupon.is_active.is_(True), Coupon.expires_at > now)
            .limit(4)
            .all()
        )
        surplus = (
            db.query(SurplusItem)
            .filter(
                SurplusItem.is_active.is_(True),
                SurplusItem.safety_status == "approved",
                SurplusItem.quantity_available > 0,
                SurplusItem.expires_at > now,
            )
            .limit(3)
            .all()
        )
        coupon_str = "; ".join(f"{c.code} ({c.title})" for c in coupons) or "No active coupons right now"
        surplus_str = (
            f" Plus {len(surplus)} safety-approved surplus meal deals starting at ₹{int(min(s.discounted_price for s in surplus))}!"
            if surplus
            else ""
        )
        return {
            "reply": f"Active student offers: {coupon_str}.{surplus_str}",
            "intent": "offers",
            "items": [],
            "suggested_route": "/surplus" if "surplus" in text else "/",
        }

    # 7. General meal / price / dietary / meal-slot discovery
    item_q = (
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
    if resolved_college_id:
        item_q = item_q.filter(Restaurant.college_id == resolved_college_id)
    if extracted_amount:
        item_q = item_q.filter(MenuItem.price <= extracted_amount)
    if veg_only:
        item_q = item_q.filter(MenuItem.is_veg.is_(True))
    elif non_veg_only:
        item_q = item_q.filter(MenuItem.is_veg.is_(False))
    if detected_slot == "late_night":
        item_q = item_q.filter(
            (MenuItem.meal_slot == "late_night") | (Restaurant.delivers_late_night.is_(True))
        )
    elif detected_slot:
        item_q = item_q.filter(MenuItem.meal_slot == detected_slot)

    matches = item_q.order_by(MenuItem.price.asc(), MenuItem.order_count.desc()).limit(5).all()
    if not matches:
        return {
            "reply": (
                "I couldn't find an exact match on your campus right now. "
                "Try asking for meals under ₹100, lunch under ₹150, vegetarian combos, active offers, or a ₹150 daily budget plan!"
            ),
            "intent": "no_match",
            "items": [],
            "suggested_route": "/",
        }

    formatted_items = [
        {
            "id": mi.id,
            "name": mi.name,
            "price": mi.price,
            "is_veg": mi.is_veg,
            "meal_slot": mi.meal_slot,
            "restaurant_id": rest.id,
            "restaurant_name": rest.name,
        }
        for mi, rest in matches
    ]
    summary = "; ".join(
        f"{m['name']} at ₹{int(m['price'])} ({m['restaurant_name']})" for m in formatted_items[:3]
    )
    prefix = f"Found {len(formatted_items)} campus meals"
    if extracted_amount:
        prefix += f" under ₹{int(extracted_amount)}"
    if detected_slot:
        prefix += f" for {detected_slot.replace('_', ' ')}"
    if veg_only:
        prefix += " (Veg)"
    return {
        "reply": f"{prefix}: {summary}.",
        "intent": "food_search",
        "items": formatted_items,
        "suggested_route": "/",
    }
