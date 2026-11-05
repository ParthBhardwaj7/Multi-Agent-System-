"""EvalForge evaluation hooks for Multi-Agent-System.

Provides non-intrusive, flag-gated extensions for:
- Non-streaming evaluation mode with structured node traces
- Explicit thread_id isolation per evaluation item
- OpenTelemetry / Langfuse trace ID export and W3C traceparent propagation
"""

from __future__ import annotations

import os
from typing import Any
from pydantic import BaseModel, Field


def is_eval_hooks_enabled() -> bool:
    """Check if evaluation hooks are enabled via environment variable."""
    return os.getenv("EVAL_HOOKS_ENABLED", "false").lower() in ("true", "1", "yes")


class AgentStep(BaseModel):
    """Detailed trace step for an individual node/agent execution."""
    node: str
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    latency_ms: float = 0.0
    tokens: dict[str, int] = Field(default_factory=dict)
    router_confidence: float | None = None
    fallback_used: bool = False
