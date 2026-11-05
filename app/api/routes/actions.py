"""Human-in-the-Loop approval routes.

Allows human approvers/admins to inspect pending actions in paused LangGraph
checkpoints and submit approval or rejection decisions.
"""

from typing import Any, cast

from fastapi import APIRouter, HTTPException, status
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentUser, RateLimitedDeps, SessionDep, get_orchestration_graph
from app.observability.logging import get_logger
from app.schemas.chat import ChatResponse

logger = get_logger(__name__)

router = APIRouter(prefix="/v1/chat", tags=["human-in-the-loop"])


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class PendingActionResponse(BaseModel):
    conversation_id: str
    has_pending_approval: bool
    pending_details: dict[str, Any] | None = None


@router.get("/{conversation_id}/pending", response_model=PendingActionResponse)
async def get_pending_action(
    conversation_id: str,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> PendingActionResponse:
    """Check if the conversation has an execution currently paused for human approval."""
    graph = get_orchestration_graph()
    config = cast(RunnableConfig, {"configurable": {"thread_id": conversation_id}})
    state_snapshot = await graph.aget_state(config)

    if not state_snapshot or not state_snapshot.tasks:
        return PendingActionResponse(conversation_id=conversation_id, has_pending_approval=False)

    for task in state_snapshot.tasks:
        if task.interrupts:
            interrupt_val = task.interrupts[0].value
            return PendingActionResponse(
                conversation_id=conversation_id,
                has_pending_approval=True,
                pending_details=interrupt_val if isinstance(interrupt_val, dict) else {},
            )

    return PendingActionResponse(conversation_id=conversation_id, has_pending_approval=False)


@router.post("/{conversation_id}/approval", response_model=ChatResponse)
async def submit_approval_decision(
    conversation_id: str,
    payload: ApprovalDecisionRequest,
    session: SessionDep,
    current_user: CurrentUser,
    _: RateLimitedDeps,
) -> ChatResponse:
    """Resume a paused agent execution with an approval or rejection decision."""
    graph = get_orchestration_graph()
    config = cast(RunnableConfig, {"configurable": {"thread_id": conversation_id}})

    state_snapshot = await graph.aget_state(config)
    if not state_snapshot or not any(t.interrupts for t in state_snapshot.tasks):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending action awaiting approval for this conversation.",
        )

    # 1. Multi-tenant Ownership & Identity Authorization check
    interrupt_task = next(t for t in state_snapshot.tasks if t.interrupts)
    interrupt_val = interrupt_task.interrupts[0].value
    if isinstance(interrupt_val, dict):
        action_owner = interrupt_val.get("user_id")
        if action_owner and action_owner != current_user.user_id and current_user.role != "admin":
            logger.warning(
                "hitl_unauthorized_approval_attempt",
                conversation_id=conversation_id,
                action_owner=action_owner,
                actor=current_user.user_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: You cannot approve or reject an action owned by another user.",
            )

        # 2. Expiration check (TTL)
        import time
        expires_at = interrupt_val.get("expires_at", 0)
        if expires_at and time.time() > float(expires_at):
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Approval request has expired.",
            )

        signature = interrupt_val.get("action_signature")
    else:
        signature = None

    logger.info(
        "resuming_hitl_action",
        conversation_id=conversation_id,
        user_id=current_user.user_id,
        decision=payload.approved,
    )

    # Resume the interrupted graph with the decision command bound to the action signature
    resume_command: Any = Command(
        resume={
            "approved": payload.approved,
            "comment": payload.comment,
            "action_signature": signature,
        }
    )
    resumed_state: dict[str, Any] = await graph.ainvoke(resume_command, config=config)

    return ChatResponse(
        conversation_id=conversation_id,
        response=resumed_state.get("final_response", ""),
        intent=resumed_state.get("intent", "general"),
        confidence=resumed_state.get("confidence", 1.0),
        selected_agent=resumed_state.get("selected_agent", "general"),
        routed_to_specialist=resumed_state.get("routed_to_specialist", False),
        usage=resumed_state.get("metadata", {}).get("usage", {}),
    )
