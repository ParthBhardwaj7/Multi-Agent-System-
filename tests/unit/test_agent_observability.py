"""Unit tests for agent observability, telemetry, and quality feedback."""

from app.observability.agent_tracer import (
    clear_observability_buffer,
    get_observability_events,
    record_quality_score,
    record_router_decision,
    record_token_usage_telemetry,
    record_tool_call_telemetry,
)


def test_observability_telemetry_flow():
    clear_observability_buffer()

    # 1. Router decision
    record_router_decision(
        span=None,
        intent="database",
        confidence=0.92,
        selected_agent="database",
        routing_reason="high_confidence",
        prompt_version="v2.0",
    )

    # 2. Tool call
    record_tool_call_telemetry(
        span=None,
        tool_name="database",
        duration_ms=45.2,
        retry_count=0,
        status="success",
    )

    # 3. Token usage & cost calculation
    token_data = record_token_usage_telemetry(
        span=None,
        model="gpt-4o-mini",
        input_tokens=1000,
        output_tokens=500,
    )
    assert token_data["total_tokens"] == 1500
    assert token_data["cost_usd"] > 0.0

    # 4. Quality score
    feedback = record_quality_score(
        conversation_id="conv-obs-1",
        score_name="accuracy",
        score_value=0.95,
        comment="Great response with correct tables",
    )
    assert feedback["score_value"] == 0.95

    events = get_observability_events()
    assert len(events) == 4
    event_types = [e["event"] for e in events]
    assert "router_decision" in event_types
    assert "tool_execution" in event_types
    assert "token_usage" in event_types
    assert "quality_score" in event_types
