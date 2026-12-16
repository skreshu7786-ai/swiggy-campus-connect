"""AI Budget Meal Planner generating daily & weekly meal combinations from live DB menus."""

from sqlalchemy.orm import Session

from app.models import MenuItem, Restaurant


def _item_dict(item: MenuItem, rest: Restaurant) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "category": item.category,
        "price": item.price,
        "original_price": item.original_price,
        "meal_slot": item.meal_slot,
        "is_veg": item.is_veg,
        "calories": item.calories,
        "restaurant_id": rest.id,
        "restaurant_name": rest.name,
    }


def generate_budget_plan(
    db: Session,
    budget: float,
    mode: str = "daily",
    college_id: int | None = None,
    dietary_preference: str = "all",
) -> dict:
    """Create a realistic daily or 7-day meal plan strictly from available DB menu items."""
    daily_budget = budget if mode == "daily" else round(budget / 7.0, 2)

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
    if college_id:
        query = query.filter(Restaurant.college_id == college_id)
    if dietary_preference == "veg":
        query = query.filter(MenuItem.is_veg.is_(True))
    elif dietary_preference == "non_veg":
        query = query.filter(MenuItem.is_veg.is_(False))

    rows = query.all()
    if not rows:
        return {
            "mode": mode,
            "input_budget": budget,
            "daily_budget": daily_budget,
            "feasible": False,
            "message": "No menu items match the selected campus and dietary filters.",
            "days": [],
        }

    by_slot: dict[str, list[tuple[MenuItem, Restaurant]]] = {
        "breakfast": [],
        "lunch": [],
        "dinner": [],
        "snacks": [],
        "late_night": [],
    }
    for item, rest in rows:
        by_slot.setdefault(item.meal_slot, []).append((item, rest))

    # Fallback pools if a specific slot is sparse on a smaller campus
    all_sorted = sorted(rows, key=lambda x: x[0].price)
    breakfast_pool = sorted(
        by_slot["breakfast"] or all_sorted, key=lambda x: x[0].price
    )
    lunch_pool = sorted(
        by_slot["lunch"] or by_slot["snacks"] or all_sorted, key=lambda x: x[0].price
    )
    dinner_pool = sorted(
        by_slot["dinner"] or by_slot["late_night"] or all_sorted, key=lambda x: x[0].price
    )

    def pick_day_plan(day_index: int) -> tuple[list[dict], float, bool]:
        """Select Breakfast + Lunch + Dinner maximizing value within daily_budget."""
        best_combo: tuple[float, list[tuple[str, MenuItem, Restaurant]]] | None = None

        # Rotate starting indices across days in weekly mode for variety
        b_cands = breakfast_pool[:6]
        l_cands = lunch_pool[:6]
        d_cands = dinner_pool[:6]

        for b_idx, (b_item, b_rest) in enumerate(b_cands):
            for l_idx, (l_item, l_rest) in enumerate(l_cands):
                for d_idx, (d_item, d_rest) in enumerate(d_cands):
                    total = b_item.price + l_item.price + d_item.price
                    if total <= daily_budget:
                        # Prefer combinations using most of the budget without exceeding,
                        # plus variety across day_index and distinct items
                        distinct_bonus = len({b_item.id, l_item.id, d_item.id}) * 15
                        variety_offset = ((b_idx + l_idx + d_idx + day_index) % 5) * 2
                        score = total + distinct_bonus - variety_offset
                        if best_combo is None or score > best_combo[0]:
                            best_combo = (
                                score,
                                [
                                    ("Breakfast", b_item, b_rest),
                                    ("Lunch", l_item, l_rest),
                                    ("Dinner", d_item, d_rest),
                                ],
                            )

        if best_combo is not None:
            meals = [
                {"slot": slot, **_item_dict(item, rest)}
                for slot, item, rest in best_combo[1]
            ]
            total_cost = round(sum(m["price"] for m in meals), 2)
            return meals, total_cost, True

        # If 3 full meals exceed a very tight budget, return the 2 cheapest balanced meals
        cheapest_b = breakfast_pool[0]
        cheapest_l = lunch_pool[0]
        two_total = round(cheapest_b[0].price + cheapest_l[0].price, 2)
        if two_total <= daily_budget:
            meals = [
                {"slot": "Breakfast", **_item_dict(*cheapest_b)},
                {"slot": "Lunch / Dinner", **_item_dict(*cheapest_l)},
            ]
            return meals, two_total, True

        cheapest = all_sorted[0]
        return (
            [{"slot": cheapest[0].meal_slot.title(), **_item_dict(*cheapest)}],
            cheapest[0].price,
            cheapest[0].price <= daily_budget,
        )

    num_days = 1 if mode == "daily" else 7
    day_names = ["Today"] if mode == "daily" else [
        "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
    ]

    days_output = []
    total_planned_spend = 0.0
    total_original_spend = 0.0

    for i in range(num_days):
        meals, day_total, feasible = pick_day_plan(i)
        day_orig = round(sum(m["original_price"] for m in meals), 2)
        total_planned_spend += day_total
        total_original_spend += day_orig
        days_output.append(
            {
                "day": day_names[i],
                "meals": meals,
                "total_cost": day_total,
                "remaining_budget": round(max(daily_budget - day_total, 0.0), 2),
                "total_calories": sum(m["calories"] for m in meals),
                "feasible": feasible,
            }
        )

    affordable_alternatives = [
        _item_dict(item, rest)
        for item, rest in all_sorted[:6]
    ]

    return {
        "mode": mode,
        "input_budget": budget,
        "daily_budget": daily_budget,
        "total_planned_spend": round(total_planned_spend, 2),
        "total_savings_vs_mrp": round(max(total_original_spend - total_planned_spend, 0.0), 2),
        "feasible": any(d["feasible"] for d in days_output),
        "days": days_output,
        "affordable_alternatives": affordable_alternatives,
    }
