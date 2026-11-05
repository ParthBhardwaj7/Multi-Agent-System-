"""Deep agent observability and tracing for Langfuse & OpenTelemetry.

Captures end-to-end multi-agent execution telemetry:
- Router decisions & intent classifications.
- Agent selections & fallbacks.
- Tool invocations, durations, arguments, and retry counts.
- Token consumption and USD pricing attribution.
- Node failures & recovery paths.
- Execution quality & feedback scores.
"""

from __future__ import annotations

import time
from typing import Any

from opentelemetry.trace import Span

from app.config.settings import get_settings
from app.observability.logging import get_logger
from app.observability.tracing import get_tracer, safe_set_attributes

logger = get_logger(__name__)
tracer = get_tracer()

# In-memory buffer for trace events and feedback scores (useful for testing and inspection)
_OBSERVABILITY_BUFFER: list[dict[str, Any]] = []


def record_router_decision(
    span: Span | None,
    *,
    intent: str | None,
    confidence: float,
    selected_agent: str,
    routing_reason: str,
    prompt_version: str | None = None,
) -> None:
    """Record router classification telemetry into the active span and observability buffer."""
    data = {
        "router.intent": intent or "unknown",
        "router.confidence": confidence,
        "router.selected_agent": selected_agent,
        "router.reason": routing_reason,
        "router.prompt_version": prompt_version or "default",
    }
    if span is not None:
        safe_set_attributes(span, data)

    _OBSERVABILITY_BUFFER.append(
        {"event": "router_decision", "data": data, "timestamp": time.time()}
    )
    logger.info("observability_router_decision", **data)


def record_tool_call_telemetry(
    span: Span | None,
    *,
    tool_name: str,
    duration_ms: float,
    retry_count: int,
    status: str,
    error: str | None = None,
) -> None:
    """Record tool execution telemetry."""
    data = {
        "tool.name": tool_name,
        "tool.duration_ms": duration_ms,
        "tool.retry_count": retry_count,
        "tool.status": status,
        "tool.error": error,
    }
    if span is not None:
        safe_set_attributes(span, data)

    _OBSERVABILITY_BUFFER.append(
        {"event": "tool_execution", "data": data, "timestamp": time.time()}
    )
    logger.info("observability_tool_execution", **data)


def record_token_usage_telemetry(
    span: Span | None,
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    """Calculate token cost and record usage telemetry."""
    settings = get_settings()
    pricing = settings.pricing.get(model, (0.15, 0.60))
    # Prices are in USD per 1M tokens
    cost_usd = ((input_tokens / 1_000_000.0) * pricing[0]) + (
        (output_tokens / 1_000_000.0) * pricing[1]
    )

    data = {
        "llm.model": model,
        "llm.input_tokens": input_tokens,
        "llm.output_tokens": output_tokens,
        "llm.total_tokens": input_tokens + output_tokens,
        "llm.cost_usd": round(cost_usd, 6),
        "total_tokens": input_tokens + output_tokens,
        "cost_usd": round(cost_usd, 6),
    }
    if span is not None:
        safe_set_attributes(span, data)

    _OBSERVABILITY_BUFFER.append({"event": "token_usage", "data": data, "timestamp": time.time()})
    return data


def record_quality_score(
    *,
    conversation_id: str,
    score_name: str,
    score_value: float,
    comment: str | None = None,
) -> dict[str, Any]:
    """Record an answer quality score (human thumbs up/down or automated judge score)."""
    score_data = {
        "conversation_id": conversation_id,
        "score_name": score_name,
        "score_value": score_value,
        "comment": comment,
        "timestamp": time.time(),
    }
    _OBSERVABILITY_BUFFER.append({"event": "quality_score", "data": score_data})
    logger.info("observability_quality_score", **score_data)
    return score_data


def get_observability_events() -> list[dict[str, Any]]:
    """Retrieve logged observability events."""
    return list(_OBSERVABILITY_BUFFER)


def clear_observability_buffer() -> None:
    """Clear memory buffer (useful between tests)."""
    _OBSERVABILITY_BUFFER.clear()
