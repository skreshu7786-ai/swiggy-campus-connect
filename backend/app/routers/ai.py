"""AI endpoints: Personalized Recommendations, Budget Meal Planner, Demand Prediction & Chatbot."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.database import get_db
from app.models import User
from app.schemas import BudgetPlanRequest, ChatbotRequest
from app.services.ai_budget_planner import generate_budget_plan
from app.services.ai_demand_forecast import predict_campus_demand
from app.services.ai_recommender import recommend_meals
from app.services.chatbot import handle_chatbot_query

router = APIRouter(prefix="/api/ai", tags=["AI & Machine Learning"])


@router.get("/recommendations")
def get_ai_recommendations(
    college_id: int | None = Query(default=None),
    max_budget: float | None = Query(default=None),
    dietary_preference: str | None = Query(default=None),
    meal_slot: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Return personalized meal recommendations using real menu prices & TF-IDF similarity."""
    return recommend_meals(
        db=db,
        user=current_user,
        college_id=college_id,
        max_budget=max_budget,
        dietary_preference=dietary_preference,
        meal_slot=meal_slot,
        limit=limit,
    )


@router.post("/budget-plan")
def create_ai_budget_plan(
    payload: BudgetPlanRequest,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Generate a daily or weekly meal plan strictly within the student's ₹ budget."""
    resolved_college = payload.college_id or (current_user.college_id if current_user else None)
    return generate_budget_plan(
        db=db,
        budget=payload.budget,
        mode=payload.mode,
        college_id=resolved_college,
        dietary_preference=payload.dietary_preference,
    )


@router.get("/demand-forecast")
def get_campus_demand_forecast(
    college_id: int | None = Query(default=None),
    restaurant_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Forecast 7-day campus demand, peak hours, prep quantities, and food waste insights."""
    return predict_campus_demand(db=db, college_id=college_id, restaurant_id=restaurant_id)


@router.post("/chatbot")
def campus_chatbot(
    payload: ChatbotRequest,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Campus Food Assistant chatbot grounded in live menus, offers, and pickup points."""
    return handle_chatbot_query(
        db=db,
        message=payload.message,
        user=current_user,
        college_id=payload.college_id,
    )
