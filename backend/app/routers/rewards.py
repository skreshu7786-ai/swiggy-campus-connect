"""Student Rewards, Loyalty Tiers, Weekly Challenges, Coupon Redemption & Leaderboard."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    ChallengeProgress,
    College,
    Coupon,
    CouponRedemption,
    LoyaltyTransaction,
    User,
    WeeklyChallenge,
)

router = APIRouter(prefix="/api/rewards", tags=["Rewards & Loyalty"])


def _compute_tier(points: int) -> str:
    if points >= 1000:
        return "Campus Legend"
    if points >= 600:
        return "Gold"
    if points >= 300:
        return "Silver"
    return "Bronze"


@router.get("/summary")
def get_my_rewards(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return user's points, tier progress, transactions, challenges, and redeemable coupons."""
    txs = (
        db.query(LoyaltyTransaction)
        .filter(LoyaltyTransaction.user_id == current_user.id)
        .order_by(LoyaltyTransaction.created_at.desc())
        .limit(25)
        .all()
    )

    challenges = db.query(WeeklyChallenge).filter(WeeklyChallenge.is_active.is_(True)).all()
    challenge_cards = []
    for ch in challenges:
        prog = (
            db.query(ChallengeProgress)
            .filter(
                ChallengeProgress.user_id == current_user.id,
                ChallengeProgress.challenge_id == ch.id,
            )
            .first()
        )
        completed = prog.completed_orders if prog else 0
        claimed = prog.is_claimed if prog else False
        challenge_cards.append(
            {
                "id": ch.id,
                "title": ch.title,
                "description": ch.description,
                "challenge_type": ch.challenge_type,
                "target_orders": ch.target_orders,
                "completed_orders": min(completed, ch.target_orders),
                "reward_points": ch.reward_points,
                "badge_name": ch.badge_name,
                "is_claimed": claimed,
                "can_claim": completed >= ch.target_orders and not claimed,
            }
        )

    now = datetime.now(timezone.utc)
    redeemable_coupons = (
        db.query(Coupon)
        .filter(Coupon.is_active.is_(True), Coupon.points_cost > 0, Coupon.expires_at > now)
        .all()
    )
    user_redemptions = {
        r.coupon_id: r.status
        for r in db.query(CouponRedemption)
        .filter(CouponRedemption.user_id == current_user.id)
        .all()
    }

    if current_user.loyalty_points >= 1000:
        next_tier = "Max Tier Reached"
    elif current_user.loyalty_points >= 600:
        next_tier = f"Campus Legend ({1000 - current_user.loyalty_points} pts away)"
    elif current_user.loyalty_points >= 300:
        next_tier = f"Gold ({600 - current_user.loyalty_points} pts away)"
    else:
        next_tier = f"Silver ({300 - current_user.loyalty_points} pts away)"

    return {
        "loyalty_points": current_user.loyalty_points,
        "loyalty_tier": current_user.loyalty_tier,
        "next_tier_info": next_tier,
        "referral_code": current_user.referral_code,
        "transactions": [
            {
                "id": t.id,
                "points": t.points,
                "tx_type": t.tx_type,
                "description": t.description,
                "created_at": t.created_at,
            }
            for t in txs
        ],
        "challenges": challenge_cards,
        "redeemable_coupons": [
            {
                "id": c.id,
                "code": c.code,
                "title": c.title,
                "description": c.description,
                "points_cost": c.points_cost,
                "user_status": user_redemptions.get(c.id),
            }
            for c in redeemable_coupons
        ],
    }


@router.post("/challenges/{challenge_id}/claim")
def claim_challenge_reward(
    challenge_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Claim bonus points upon completing a challenge (transaction-safe, duplicate-proof)."""
    ch = db.query(WeeklyChallenge).filter(WeeklyChallenge.id == challenge_id).first()
    if not ch:
        raise HTTPException(status_code=404, detail="Challenge not found")
    prog = (
        db.query(ChallengeProgress)
        .filter(
            ChallengeProgress.user_id == current_user.id,
            ChallengeProgress.challenge_id == ch.id,
        )
        .with_for_update()
        .first()
    )
    if not prog or prog.completed_orders < ch.target_orders:
        raise HTTPException(status_code=400, detail="Challenge target not met yet")
    if prog.is_claimed:
        raise HTTPException(status_code=400, detail="Reward already claimed")

    locked_user = db.query(User).filter(User.id == current_user.id).with_for_update().first()
    prog.is_claimed = True
    locked_user.loyalty_points += ch.reward_points
    locked_user.loyalty_tier = _compute_tier(locked_user.loyalty_points)
    db.add(
        LoyaltyTransaction(
            user_id=locked_user.id,
            points=ch.reward_points,
            tx_type="challenge",
            description=f"Completed challenge '{ch.title}' ({ch.badge_name})",
            reference_id=f"challenge:{ch.id}:{locked_user.id}",
        )
    )
    db.commit()
    return {
        "loyalty_points": locked_user.loyalty_points,
        "loyalty_tier": locked_user.loyalty_tier,
        "message": f"Claimed +{ch.reward_points} pts!",
    }


@router.post("/redeem/{coupon_id}")
def redeem_coupon(
    coupon_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Spend loyalty points to unlock a student coupon code (prevents duplicate redemption)."""
    now = datetime.now(timezone.utc)
    coupon = (
        db.query(Coupon)
        .filter(Coupon.id == coupon_id, Coupon.is_active.is_(True), Coupon.expires_at > now)
        .first()
    )
    if not coupon:
        raise HTTPException(status_code=404, detail="Coupon not found or expired")

    existing = (
        db.query(CouponRedemption)
        .filter(
            CouponRedemption.coupon_id == coupon.id,
            CouponRedemption.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Coupon {coupon.code} has already been redeemed ({existing.status})",
        )

    locked_user = db.query(User).filter(User.id == current_user.id).with_for_update().first()
    if locked_user.loyalty_points < coupon.points_cost:
        raise HTTPException(status_code=400, detail="Insufficient loyalty points")

    locked_user.loyalty_points -= coupon.points_cost
    locked_user.loyalty_tier = _compute_tier(locked_user.loyalty_points)
    db.add(
        CouponRedemption(
            coupon_id=coupon.id,
            user_id=locked_user.id,
            redeemed_points=coupon.points_cost,
            status="unlocked",
        )
    )
    db.add(
        LoyaltyTransaction(
            user_id=locked_user.id,
            points=-coupon.points_cost,
            tx_type="redeem",
            description=f"Redeemed coupon {coupon.code} ({coupon.title})",
            reference_id=f"redeem:{coupon.id}:{locked_user.id}",
        )
    )
    db.commit()
    return {
        "coupon_code": coupon.code,
        "remaining_points": locked_user.loyalty_points,
        "message": f"Unlocked coupon {coupon.code}! Apply it at checkout.",
    }


@router.get("/leaderboard")
def campus_leaderboard(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Top active students by loyalty points on campus."""
    query = (
        db.query(User, College)
        .outerjoin(College, College.id == User.college_id)
        .filter(User.role == "student", User.is_active.is_(True), User.is_deleted.is_(False))
    )
    if college_id:
        query = query.filter(User.college_id == college_id)
    rows = query.order_by(User.loyalty_points.desc()).limit(10).all()
    return [
        {
            "rank": idx + 1,
            "name": u.name,
            "college": c.short_name if c else "Campus",
            "loyalty_points": u.loyalty_points,
            "loyalty_tier": u.loyalty_tier,
        }
        for idx, (u, c) in enumerate(rows)
    ]
