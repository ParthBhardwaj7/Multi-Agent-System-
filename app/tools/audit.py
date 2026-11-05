"""Tool audit logging implementation.

Persists tool execution audits in the `tool_audit_logs` table asynchronously
or falls back to structured logging when a database session is unavailable.
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ToolAuditLog
from app.observability.logging import get_logger

logger = get_logger(__name__)


async def record_tool_audit(
    *,
    tool_name: str,
    status: str,
    latency_ms: float,
    input_payload: dict[str, Any],
    output_payload: dict[str, Any] | None = None,
    user_id: str | None = None,
    conversation_id: str | None = None,
    request_id: str | None = None,
    idempotency_key: str | None = None,
    error_message: str | None = None,
    session: AsyncSession | None = None,
) -> None:
    """Record an audit entry for a tool execution."""
    safe_input = _redact_secrets(input_payload)
    safe_output = _redact_secrets(output_payload or {})

    # Structured log
    logger.info(
        "tool_audit_entry",
        tool_name=tool_name,
        status=status,
        latency_ms=latency_ms,
        user_id=user_id,
        conversation_id=conversation_id,
        idempotency_key=idempotency_key,
        error=error_message,
    )

    if session is not None:
        try:
            entry = ToolAuditLog(
                tool_name=tool_name,
                status=status,
                latency_ms=latency_ms,
                user_id=user_id,
                conversation_id=conversation_id,
                request_id=request_id,
                idempotency_key=idempotency_key,
                input_payload=safe_input,
                output_payload=safe_output,
                error_message=error_message,
            )
            session.add(entry)
            await session.flush()
        except Exception as exc:  # noqa: BLE001 - audit logging failure must never fail the tool
            logger.warning("tool_audit_db_persist_failed", error_type=type(exc).__name__)


def _redact_secrets(payload: dict[str, Any]) -> dict[str, Any]:
    """Redact sensitive keys like passwords, tokens, hashes in audit logs."""
    sensitive_keys = {"password", "secret", "token", "key", "api_key", "password_hash"}
    cleaned: dict[str, Any] = {}
    for k, v in payload.items():
        if any(s in k.lower() for s in sensitive_keys):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = _redact_secrets(v)
        else:
            cleaned[k] = v
    return cleaned
