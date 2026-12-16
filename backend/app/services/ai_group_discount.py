"""AI Smart Group Discount Engine & Automatic Bill Splitting Calculator."""


def calculate_group_discount(
    member_count: int,
    subtotal: float,
    participates_group_discount: bool = True,
    max_discount_cap: float = 17.0,
) -> dict:
    """Compute sustainable group discount tier based on participant count and order economics."""
    if not participates_group_discount:
        return {
            "discount_percent": 0.0,
            "reason": "This restaurant does not participate in group discounts.",
            "next_tier_hint": "Shared delivery fee savings still apply!",
        }
    if member_count < 2 or subtotal <= 0:
        return {
            "discount_percent": 0.0,
            "reason": "Add at least 2 students to unlock 5% group savings.",
            "next_tier_hint": f"Invite {max(2 - member_count, 1)} more friend(s) for 5% off!",
        }

    if member_count >= 10:
        base_pct = 15.0
        reason = "10+ Squad Mega Tier (15% group discount)"
        next_hint = "Maximum squad discount tier unlocked!"
    elif member_count >= 5:
        base_pct = 10.0
        reason = "5+ Hostel Group Tier (10% group discount)"
        next_hint = f"Add {10 - member_count} more student(s) to unlock 15% off!"
    else:
        base_pct = 5.0
        reason = "2+ Friends Starter Tier (5% group discount)"
        next_hint = f"Add {5 - member_count} more student(s) to unlock 10% off!"

    value_bonus = 2.0 if subtotal >= 600 else 0.0
    total_pct = min(base_pct + value_bonus, max_discount_cap)
    if value_bonus > 0 and total_pct > base_pct:
        reason += " + 2% High-Value Order Bonus"

    return {
        "discount_percent": total_pct,
        "reason": reason,
        "next_tier_hint": next_hint,
    }


def compute_member_splits(
    member_subtotals: dict[int, float],
    discount_percent: float,
    delivery_fee: float,
) -> tuple[float, float, dict[int, float]]:
    """Compute discount amount, grand total, and exact per-member split (no tax)."""
    gross_subtotal = sum(member_subtotals.values())
    discount_amount = round(gross_subtotal * (discount_percent / 100.0), 2)
    member_count = max(len(member_subtotals), 1)
    shared_delivery = round(delivery_fee / member_count, 2) if gross_subtotal > 0 else 0.0

    splits: dict[int, float] = {}
    for uid, uid_subtotal in member_subtotals.items():
        if gross_subtotal > 0:
            proportion = uid_subtotal / gross_subtotal
            uid_discount = discount_amount * proportion
            splits[uid] = round(max(uid_subtotal - uid_discount + shared_delivery, 0.0), 2)
        else:
            splits[uid] = 0.0

    grand_total = round(
        max(gross_subtotal - discount_amount + (delivery_fee if gross_subtotal > 0 else 0.0), 0.0),
        2,
    )
    return discount_amount, grand_total, splits


def compute_member_splits_with_tax(
    member_subtotals: dict[int, float],
    discount_percent: float,
    delivery_fee: float,
    tax_rate: float = 0.05,
) -> tuple[float, float, float, dict[int, float]]:
    """Compute discount, GST tax, grand total, and proportional per-member split."""
    gross_subtotal = sum(member_subtotals.values())
    discount_amount = round(gross_subtotal * (discount_percent / 100.0), 2)
    taxable = max(gross_subtotal - discount_amount, 0.0)
    tax_amount = round(taxable * tax_rate, 2) if gross_subtotal > 0 else 0.0
    member_count = max(len(member_subtotals), 1)
    shared_delivery = round(delivery_fee / member_count, 2) if gross_subtotal > 0 else 0.0

    splits: dict[int, float] = {}
    for uid, uid_subtotal in member_subtotals.items():
        if gross_subtotal > 0:
            proportion = uid_subtotal / gross_subtotal
            uid_discount = discount_amount * proportion
            uid_tax = tax_amount * proportion
            splits[uid] = round(max(uid_subtotal - uid_discount + uid_tax + shared_delivery, 0.0), 2)
        else:
            splits[uid] = 0.0

    grand_total = round(
        max(taxable + tax_amount + (delivery_fee if gross_subtotal > 0 else 0.0), 0.0), 2
    )
    return discount_amount, tax_amount, grand_total, splits
