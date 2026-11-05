"""Node trace extractor for evaluation runs."""

from __future__ import annotations

from typing import Any
from app.eval_hooks import AgentStep


def extract_node_trace(final_state: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert graph execution artifacts into structured AgentStep traces."""
    steps: list[dict[str, Any]] = []

    # 1. Router step
    intent = final_state.get("intent")
    confidence = final_state.get("confidence")
    fallback_reason = final_state.get("fallback_reason")
    steps.append(
        AgentStep(
            node="router",
            input={"query": final_state.get("current_query", "")},
            output={"intent": intent, "confidence": confidence},
            latency_ms=0.0,
            router_confidence=float(confidence) if confidence is not None else None,
            fallback_used=bool(fallback_reason),
        ).model_dump()
    )

    # 2. Policy / agent selection step
    selected_agent = final_state.get("selected_agent", "general")
    routed_to_specialist = final_state.get("routed_to_specialist", False)
    steps.append(
        AgentStep(
            node="policy",
            input={"intent": intent, "confidence": confidence},
            output={"selected_agent": selected_agent, "routed_to_specialist": routed_to_specialist},
            fallback_used=bool(fallback_reason),
        ).model_dump()
    )

    # 3. Specialist execution step
    specialist_res = final_state.get("specialist_result")
    if specialist_res:
        if hasattr(specialist_res, "payload"):
            payload = specialist_res.payload
            agent_name = specialist_res.agent
            status = specialist_res.status
            latency = specialist_res.latency_ms
        elif isinstance(specialist_res, dict):
            payload = specialist_res.get("payload", {})
            agent_name = specialist_res.get("agent", "specialist")
            status = specialist_res.get("status", "ok")
            latency = specialist_res.get("latency_ms", 0.0)
        else:
            payload, agent_name, status, latency = {}, "specialist", "ok", 0.0

        # Extract tool calls if any
        tool_calls: list[dict[str, Any]] = []
        if isinstance(payload, dict):
            if "query" in payload:
                tool_calls.append({"tool": "search", "query": payload.get("query")})
            if "table" in payload:
                tool_calls.append({"tool": "database_query", "table": payload.get("table")})

        steps.append(
            AgentStep(
                node=agent_name,
                input={"query": final_state.get("current_query", "")},
                output={"status": status, "payload_keys": list(payload.keys()) if isinstance(payload, dict) else []},
                tool_calls=tool_calls,
                latency_ms=float(latency),
            ).model_dump()
        )

    # 4. Synthesizer step
    steps.append(
        AgentStep(
            node="synthesizer",
            input={"selected_agent": selected_agent},
            output={"response_length": len(final_state.get("final_response", ""))},
            latency_ms=0.0,
        ).model_dump()
    )

    return steps
