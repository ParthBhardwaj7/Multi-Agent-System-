"""Deterministic routing policy node for the LangGraph orchestration.

The Router LLM proposes (intent, confidence); THIS code decides which agent
runs. It also applies:
1. Tool-authorization pre-checks so unauthorized database requests are re-routed.
2. Sensitivity pre-checks to flag operations requiring Human-in-the-Loop approval.
"""

from typing import Any

from app.config.settings import get_settings
from app.graph.state import GraphState
from app.observability import metrics
from app.observability.logging import get_logger
from app.tools.policies import RoutingPolicy

logger = get_logger(__name__)

_SENSITIVE_KEYWORDS: tuple[str, ...] = (
    "drop table",
    "delete from",
    "truncate table",
    "alter table",
    "modify schema",
    "grant role",
    "purge user",
    "bulk export",
    "bulk delete",
)


def check_sensitivity(query: str) -> tuple[bool, str | None]:
    """Flag queries that perform destructive, schema-altering, or bulk operations."""
    lowered = query.lower()
    for kw in _SENSITIVE_KEYWORDS:
        if kw in lowered:
            return True, f"Operation contains sensitive action: '{kw}'"
    return False, None


async def policy_node(state: GraphState) -> dict[str, Any]:
    decision = RoutingPolicy().decide(
        state.get("intent"),
        float(state.get("confidence", 0.0)),
    )
    fallback_reason = state.get("fallback_reason")
    if decision.reason != "high_confidence" and fallback_reason is None:
        fallback_reason = decision.reason

    # Specialist requested but not authorized for this role -> deterministic re-route.
    if (
        decision.selected_agent == "database"
        and state.get("user_role") not in get_settings().db_agent_roles
    ):
        logger.info("policy_reroute_unauthorized", from_agent="database")
        metrics.router_fallback_total.labels(reason="tool_authorization").inc()
        return {
            "selected_agent": "general",
            "routed_to_specialist": False,
            "fallback_reason": "tool_authorization",
            "requires_approval": False,
        }

    if not decision.routed_to_specialist and state.get("intent") in ("search", "database"):
        metrics.router_fallback_total.labels(reason=decision.reason).inc()

    logger.info(
        "policy_decided",
        selected_agent=decision.selected_agent,
        reason=decision.reason,
        confidence=state.get("confidence"),
    )

    import time

    requires_approval, approval_reason = check_sensitivity(state.get("current_query", ""))
    approval_expires_at = time.time() + 900.0 if requires_approval else None

    return {
        "selected_agent": decision.selected_agent,
        "routed_to_specialist": decision.routed_to_specialist,
        "fallback_reason": fallback_reason,
        "requires_approval": requires_approval,
        "pending_action": "sensitive_execution" if requires_approval else None,
        "approval_reason": approval_reason,
        "approval_expires_at": approval_expires_at,
    }
