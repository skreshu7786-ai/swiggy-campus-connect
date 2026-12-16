"""Colleges, pickup points, student reviews, and moderated campus food community."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    College,
    CommunityComment,
    CommunityPost,
    CommunityPostLike,
    ContentReport,
    PickupPoint,
    Restaurant,
    Review,
    User,
)
from app.schemas import (
    CollegeOut,
    CommunityCommentCreate,
    CommunityPostCreate,
    ContentReportCreate,
    PickupPointOut,
    ReviewCreate,
)

router = APIRouter(prefix="/api/campus", tags=["Campus & Community"])


@router.get("/colleges", response_model=list[CollegeOut])
def list_colleges(db: Session = Depends(get_db)):
    """List active colleges and their designated pickup points."""
    return (
        db.query(College)
        .filter(College.is_active.is_(True), College.is_deleted.is_(False))
        .order_by(College.id)
        .all()
    )


@router.get("/pickup-points", response_model=list[PickupPointOut])
def list_pickup_points(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List designated hostel, department, and campus pickup locations."""
    query = db.query(PickupPoint).filter(
        PickupPoint.is_active.is_(True), PickupPoint.is_deleted.is_(False)
    )
    if college_id:
        query = query.filter(PickupPoint.college_id == college_id)
    return query.order_by(PickupPoint.id).all()


@router.get("/reviews")
def list_reviews(
    restaurant_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List non-deleted student food reviews and ratings."""
    query = (
        db.query(Review, User, Restaurant)
        .join(User, User.id == Review.user_id)
        .join(Restaurant, Restaurant.id == Review.restaurant_id)
        .filter(Review.is_deleted.is_(False))
    )
    if restaurant_id:
        query = query.filter(Review.restaurant_id == restaurant_id)
    rows = query.order_by(Review.created_at.desc()).limit(30).all()
    return [
        {
            "id": rev.id,
            "user_name": u.name,
            "restaurant_id": rest.id,
            "restaurant_name": rest.name,
            "rating": rev.rating,
            "comment": rev.comment,
            "recommended_dish": rev.recommended_dish,
            "created_at": rev.created_at,
        }
        for rev, u, rest in rows
    ]


@router.post("/reviews", status_code=201)
def create_review(
    payload: ReviewCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit a student review and update restaurant aggregate rating."""
    rest = (
        db.query(Restaurant)
        .filter(Restaurant.id == payload.restaurant_id, Restaurant.is_deleted.is_(False))
        .first()
    )
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    review = Review(
        user_id=current_user.id,
        restaurant_id=rest.id,
        order_id=payload.order_id,
        rating=payload.rating,
        comment=payload.comment.strip(),
        recommended_dish=payload.recommended_dish,
    )
    db.add(review)

    total_score = rest.rating * rest.total_ratings + payload.rating
    rest.total_ratings += 1
    rest.rating = round(total_score / rest.total_ratings, 2)

    db.commit()
    db.refresh(review)
    return {"id": review.id, "message": "Review submitted", "new_restaurant_rating": rest.rating}


@router.get("/community")
def list_community_posts(
    college_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List visible campus community posts with comments count."""
    query = (
        db.query(CommunityPost, User, College)
        .join(User, User.id == CommunityPost.user_id)
        .join(College, College.id == CommunityPost.college_id)
        .filter(CommunityPost.is_hidden.is_(False), CommunityPost.is_deleted.is_(False))
    )
    if college_id:
        query = query.filter(CommunityPost.college_id == college_id)
    rows = query.order_by(CommunityPost.created_at.desc()).limit(30).all()

    post_ids = [post.id for post, _, _ in rows] or [-1]
    comments = (
        db.query(CommunityComment, User)
        .join(User, User.id == CommunityComment.user_id)
        .filter(CommunityComment.post_id.in_(post_ids), CommunityComment.is_deleted.is_(False))
        .order_by(CommunityComment.created_at.asc())
        .all()
    )
    comments_by_post: dict[int, list[dict]] = {}
    for c, u in comments:
        comments_by_post.setdefault(c.post_id, []).append(
            {
                "id": c.id,
                "author_name": u.name,
                "content": c.content,
                "created_at": c.created_at,
            }
        )

    return [
        {
            "id": post.id,
            "author_name": u.name,
            "author_tier": u.loyalty_tier,
            "college_id": col.id,
            "college_name": col.short_name,
            "title": post.title,
            "content": post.content,
            "category": post.category,
            "likes_count": post.likes_count,
            "comments": comments_by_post.get(post.id, []),
            "created_at": post.created_at,
        }
        for post, u, col in rows
    ]


@router.post("/community", status_code=201)
def create_community_post(
    payload: CommunityPostCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Publish a campus food community post."""
    college = db.query(College).filter(College.id == payload.college_id).first()
    if not college:
        raise HTTPException(status_code=404, detail="College not found")
    post = CommunityPost(
        user_id=current_user.id,
        college_id=payload.college_id,
        title=payload.title.strip(),
        content=payload.content.strip(),
        category=payload.category,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return {"id": post.id, "message": "Community post published"}


@router.post("/community/{post_id}/like")
def like_community_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggle upvote on a campus community post (1 like per user enforced)."""
    post = (
        db.query(CommunityPost)
        .filter(CommunityPost.id == post_id, CommunityPost.is_deleted.is_(False))
        .first()
    )
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    existing = (
        db.query(CommunityPostLike)
        .filter(
            CommunityPostLike.post_id == post.id,
            CommunityPostLike.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        db.delete(existing)
        post.likes_count = max(post.likes_count - 1, 0)
        liked = False
    else:
        db.add(CommunityPostLike(post_id=post.id, user_id=current_user.id))
        post.likes_count += 1
        liked = True
    db.commit()
    return {"id": post.id, "likes_count": post.likes_count, "liked": liked}


@router.post("/community/{post_id}/comments", status_code=201)
def add_community_comment(
    post_id: int,
    payload: CommunityCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a comment to a campus community post."""
    post = (
        db.query(CommunityPost)
        .filter(CommunityPost.id == post_id, CommunityPost.is_deleted.is_(False))
        .first()
    )
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    comment = CommunityComment(
        post_id=post.id,
        user_id=current_user.id,
        content=payload.content.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {
        "id": comment.id,
        "author_name": current_user.name,
        "content": comment.content,
        "created_at": comment.created_at,
    }


@router.post("/reports", status_code=201)
def report_content(
    payload: ContentReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Report an inappropriate community post or review to platform moderators."""
    if not payload.post_id and not payload.review_id:
        raise HTTPException(status_code=400, detail="Specify post_id or review_id to report")

    if payload.post_id:
        post = db.query(CommunityPost).filter(CommunityPost.id == payload.post_id).first()
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        post.is_flagged = True

    report = ContentReport(
        reporter_user_id=current_user.id,
        post_id=payload.post_id,
        review_id=payload.review_id,
        reason=payload.reason.strip(),
        status="open",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "message": "Report submitted to campus moderators"}
