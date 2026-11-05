"""Tracing helpers for Multi-Agent-System: W3C traceparent and trace ID headers."""

from __future__ import annotations

import re
from typing import Any
from fastapi import Request, Response
from opentelemetry import trace


def extract_traceparent(request: Request) -> str | None:
    """Extract W3C traceparent header if present."""
    return request.headers.get("traceparent")


def get_current_trace_id() -> str | None:
    """Return active OTel trace ID formatted as a 32-char hex string."""
    span = trace.get_current_span()
    if span and span.get_span_context().is_valid:
        return format(span.get_span_context().trace_id, "032x")
    return None


def inject_trace_headers(response: Response, langfuse_trace_id: str | None = None) -> None:
    """Inject x-langfuse-trace-id and x-trace-id headers."""
    trace_id = langfuse_trace_id or get_current_trace_id()
    if trace_id:
        response.headers["x-langfuse-trace-id"] = trace_id
        response.headers["x-trace-id"] = trace_id
