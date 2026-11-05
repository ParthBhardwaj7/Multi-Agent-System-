"""Quality feedback and scoring route for agent observability and evaluation."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentUser, RateLimitedDeps
from app.observability.agent_tracer import record_quality_score

router = APIRouter(prefix="/v1/chat", tags=["observability"])


class QualityFeedbackRequest(BaseModel):
    score_name: str = Field(default="user_rating", min_length=1, max_length=64)
    score_value: float = Field(ge=0.0, le=1.0)
    comment: str | None = Field(default=None, max_length=1000)


class QualityFeedbackResponse(BaseModel):
    recorded: bool
    conversation_id: str
    score_name: str
    score_value: float


@router.post("/{conversation_id}/feedback", response_model=QualityFeedbackResponse)
async def submit_feedback(
    conversation_id: str,
    payload: QualityFeedbackRequest,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> QualityFeedbackResponse:
    """Submit quality score (e.g. human thumbs up/down, satisfaction rating, or judge eval)."""
    res = record_quality_score(
        conversation_id=conversation_id,
        score_name=payload.score_name,
        score_value=payload.score_value,
        comment=payload.comment,
    )
    return QualityFeedbackResponse(
        recorded=True,
        conversation_id=conversation_id,
        score_name=res["score_name"],
        score_value=res["score_value"],
    )
