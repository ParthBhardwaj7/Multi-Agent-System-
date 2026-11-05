"""Base class and execution engine for robust, enterprise-grade tools.

Enforces:
- Strict Pydantic v2 input and output validation.
- Per-tool RBAC authorization checks.
- Per-tool execution timeouts.
- Exponential backoff retries with jitter via tenacity.
- Redis/in-memory idempotency caching to prevent duplicate executions.
- Structured and database audit logging.
- Graceful error containment.
"""

from __future__ import annotations

import abc
import asyncio
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthorizationError, ToolError, ToolValidationError
from app.core.retry import with_retries
from app.observability import metrics
from app.observability.logging import get_logger
from app.observability.tracing import get_tracer, record_error, safe_set_attributes
from app.tools.audit import record_tool_audit

logger = get_logger(__name__)
tracer = get_tracer()

InT = TypeVar("InT", bound=BaseModel)
OutT = TypeVar("OutT", bound=BaseModel)

# In-memory LRU-like fallback when Redis is unavailable or unconfigured
_LOCAL_IDEMPOTENCY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


@dataclass
class ToolContext:
    """Runtime context passed into every robust tool execution."""

    user_id: str = "anonymous"
    user_role: str = "user"
    tenant_id: str = "default"
    conversation_id: str | None = None
    request_id: str | None = None
    session: AsyncSession | None = None
    redis: Any | None = None  # redis.asyncio.Redis instance if available


class CircuitBreaker:
    """Protects external dependencies from thundering herd and cascading failures."""

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state: Literal["CLOSED", "OPEN", "HALF_OPEN"] = "CLOSED"
        self.failure_count = 0
        self.last_failure_time = 0.0

    def before_execution(self) -> None:
        now = time.time()
        if self.state == "OPEN":
            if now - self.last_failure_time > self.recovery_timeout:
                self.state = "HALF_OPEN"
                logger.info("circuit_breaker_probing_half_open")
            else:
                raise ToolError(
                    "Circuit breaker is OPEN. Dependency is temporarily unavailable.",
                    retryable=False,
                )

    def on_success(self) -> None:
        self.failure_count = 0
        self.state = "CLOSED"

    def on_failure(self) -> None:
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            logger.warning("circuit_breaker_opened", failure_count=self.failure_count)


class RobustTool(Generic[InT, OutT], abc.ABC):
    """Abstract base for robust tools. Subclasses define schemas and _execute_impl."""

    name: str = "robust_tool"
    args_schema: type[InT]
    return_schema: type[OutT]

    allowed_roles: set[str] | None = None  # None = any authenticated user
    timeout_seconds: float = 10.0
    max_retries: int = 2
    idempotent: bool = True
    idempotency_ttl_seconds: int = 300
    is_side_effecting: bool = False
    _circuit_breaker: CircuitBreaker | None = None

    def __init__(self) -> None:
        self._circuit_breaker = CircuitBreaker()

    @property
    def circuit_breaker(self) -> CircuitBreaker:
        if self._circuit_breaker is None:
            self._circuit_breaker = CircuitBreaker()
        return self._circuit_breaker

    @circuit_breaker.setter
    def circuit_breaker(self, value: CircuitBreaker) -> None:
        self._circuit_breaker = value

    @abc.abstractmethod
    async def _execute_impl(self, context: ToolContext, validated_input: InT) -> OutT:
        """Physical tool implementation executed after validation & authorization."""

    def compute_idempotency_key(
        self,
        user_id: str,
        input_data: BaseModel | dict[str, Any],
        tenant_id: str = "default",
    ) -> str:
        """Deterministic hash for request deduplication scoped by tenant, user, tool, and args."""
        dumped = input_data.model_dump() if isinstance(input_data, BaseModel) else input_data
        canonical = json.dumps(dumped, sort_keys=True, default=str)
        raw = f"{tenant_id}:{user_id}:{self.name}:{canonical}"
        return hashlib.sha256(raw.encode()).hexdigest()

    async def _check_idempotency(self, key: str, redis: Any | None) -> dict[str, Any] | None:
        if redis is not None:
            try:
                cached = await redis.get(f"idempotency:{key}")
                if cached:
                    return json.loads(cached)
            except Exception as exc:  # noqa: BLE001
                logger.debug("idempotency_redis_check_failed", error=str(exc))

        # Check local cache
        now = time.time()
        entry = _LOCAL_IDEMPOTENCY_CACHE.get(key)
        if entry:
            exp, val = entry
            if now < exp:
                return val
            _LOCAL_IDEMPOTENCY_CACHE.pop(key, None)
        return None

    async def _store_idempotency(
        self,
        key: str,
        value: dict[str, Any],
        redis: Any | None,
        ttl: int | None = None,
    ) -> None:
        expiry = ttl or self.idempotency_ttl_seconds
        if redis is not None:
            try:
                await redis.set(
                    f"idempotency:{key}",
                    json.dumps(value, default=str),
                    ex=expiry,
                )
                return
            except Exception as exc:  # noqa: BLE001
                logger.debug("idempotency_redis_store_failed", error=str(exc))

        # Store in local cache (prune if exceeds 1000 items)
        if len(_LOCAL_IDEMPOTENCY_CACHE) > 1000:
            _LOCAL_IDEMPOTENCY_CACHE.clear()
        _LOCAL_IDEMPOTENCY_CACHE[key] = (time.time() + expiry, value)

    async def reconcile_operation(
        self,
        key: str,
        resolved_output: dict[str, Any],
        redis: Any | None = None,
    ) -> None:
        """Resolve an UNCONFIRMED_TIMEOUT or IN_PROGRESS lease with a reconciled outcome."""
        await self._store_idempotency(key, resolved_output, redis)

    async def run(
        self,
        context: ToolContext,
        input_args: InT | dict[str, Any],
    ) -> OutT:
        """Execute tool wrapped in validation, permissions, timeouts, retries, and audit."""
        start = time.monotonic()
        span = tracer.start_span(f"tool.{self.name}")
        safe_set_attributes(
            span,
            {
                "tool.name": self.name,
                "tool.user_id": context.user_id,
                "tool.user_role": context.user_role,
            },
        )
        metrics.tool_requests_total.labels(tool=self.name, status="started").inc()

        # 0. Circuit Breaker protection check
        self.circuit_breaker.before_execution()

        # 1. Input validation
        raw_payload = input_args.model_dump() if isinstance(input_args, BaseModel) else input_args
        try:
            if isinstance(input_args, self.args_schema):
                validated_input = input_args
            else:
                validated_input = self.args_schema.model_validate(input_args)
        except ValidationError as exc:
            latency_ms = round((time.monotonic() - start) * 1000, 1)
            metrics.tool_requests_total.labels(tool=self.name, status="error").inc()
            metrics.tool_errors_total.labels(tool=self.name, error_type="validation_error").inc()
            record_error(span, exc)
            span.end()
            await record_tool_audit(
                tool_name=self.name,
                status="error",
                latency_ms=latency_ms,
                input_payload=raw_payload,
                user_id=context.user_id,
                conversation_id=context.conversation_id,
                request_id=context.request_id,
                error_message=f"Input validation error: {exc}",
                session=context.session,
            )
            raise ToolValidationError(f"Invalid inputs for tool {self.name}: {exc}") from exc

        # 2. RBAC Permissions check
        if self.allowed_roles is not None and context.user_role not in self.allowed_roles:
            latency_ms = round((time.monotonic() - start) * 1000, 1)
            metrics.tool_requests_total.labels(tool=self.name, status="error").inc()
            metrics.tool_errors_total.labels(tool=self.name, error_type="unauthorized").inc()
            err_msg = f"Role '{context.user_role}' is not authorized to use tool '{self.name}'"
            auth_exc = AuthorizationError(err_msg)
            record_error(span, auth_exc)
            span.end()
            await record_tool_audit(
                tool_name=self.name,
                status="unauthorized",
                latency_ms=latency_ms,
                input_payload=raw_payload,
                user_id=context.user_id,
                conversation_id=context.conversation_id,
                request_id=context.request_id,
                error_message=err_msg,
                session=context.session,
            )
            raise auth_exc

        # 3. Idempotency Check & Pre-dispatch Lease
        idempotency_key: str | None = None
        if self.idempotent:
            idempotency_key = self.compute_idempotency_key(
                context.user_id, validated_input, tenant_id=context.tenant_id
            )
            cached_result = await self._check_idempotency(idempotency_key, context.redis)
            if cached_result is not None:
                if cached_result.get("__status__") == "IN_PROGRESS":
                    raise ToolError(
                        f"Concurrent execution lease active for '{idempotency_key[:12]}'",
                        retryable=False,
                    )
                if cached_result.get("__status__") == "UNCONFIRMED_TIMEOUT":
                    raise ToolError(
                        f"Previous execution timed out unconfirmed. "
                        f"Reconciliation required for '{idempotency_key[:12]}'",
                        retryable=False,
                    )
                latency_ms = round((time.monotonic() - start) * 1000, 1)
                metrics.tool_requests_total.labels(tool=self.name, status="cached").inc()
                span.set_attribute("tool.status", "cached")
                span.end()
                await record_tool_audit(
                    tool_name=self.name,
                    status="cached",
                    latency_ms=latency_ms,
                    input_payload=raw_payload,
                    output_payload=cached_result,
                    user_id=context.user_id,
                    conversation_id=context.conversation_id,
                    request_id=context.request_id,
                    idempotency_key=idempotency_key,
                    session=context.session,
                )
                return self.return_schema.model_validate(cached_result)

            # Pre-dispatch lease for side-effecting operations (concurrency guard)
            if self.is_side_effecting:
                await self._store_idempotency(
                    idempotency_key,
                    {"__status__": "IN_PROGRESS", "started_at": time.time()},
                    context.redis,
                    ttl=60,
                )

        # 4. Execution with timeout and safe retry policy
        async def _run_with_timeout() -> OutT:
            return await asyncio.wait_for(
                self._execute_impl(context, validated_input),
                timeout=self.timeout_seconds,
            )

        status = "success"
        error_msg: str | None = None
        result: OutT | None = None
        effective_retries = 0 if self.is_side_effecting else self.max_retries
        try:
            if effective_retries > 0:
                result = await with_retries(
                    _run_with_timeout,
                    max_attempts=effective_retries + 1,
                    initial_wait=0.2,
                    max_wait=2.0,
                )
            else:
                result = await _run_with_timeout()

            # 5. Output validation
            if not isinstance(result, self.return_schema):
                result = self.return_schema.model_validate(result)

            # Store in idempotency cache
            if self.idempotent and idempotency_key is not None:
                await self._store_idempotency(
                    idempotency_key, result.model_dump(), context.redis
                )

            self.circuit_breaker.on_success()
            metrics.tool_requests_total.labels(tool=self.name, status="success").inc()
            span.set_attribute("tool.status", "success")
        except TimeoutError as exc:
            self.circuit_breaker.on_failure()
            status = "timeout"
            error_msg = f"Tool '{self.name}' timed out after {self.timeout_seconds}s"
            if self.is_side_effecting and idempotency_key is not None:
                await self._store_idempotency(
                    idempotency_key,
                    {"__status__": "UNCONFIRMED_TIMEOUT", "timed_out_at": time.time()},
                    context.redis,
                    ttl=86400,
                )
            metrics.tool_requests_total.labels(tool=self.name, status="error").inc()
            metrics.tool_errors_total.labels(tool=self.name, error_type="timeout").inc()
            record_error(span, exc)
            raise ToolError(error_msg, retryable=not self.is_side_effecting) from exc
        except Exception as exc:
            self.circuit_breaker.on_failure()
            status = "error"
            error_msg = f"Tool '{self.name}' failed: {exc}"
            metrics.tool_requests_total.labels(tool=self.name, status="error").inc()
            metrics.tool_errors_total.labels(
                tool=self.name, error_type=type(exc).__name__
            ).inc()
            record_error(span, exc)
            raise
        finally:
            latency_ms = round((time.monotonic() - start) * 1000, 1)
            span.end()
            output_dict = result.model_dump() if result is not None else None
            from app.observability.agent_tracer import record_tool_call_telemetry

            record_tool_call_telemetry(
                span=span,
                tool_name=self.name,
                duration_ms=latency_ms,
                retry_count=self.max_retries,
                status=status,
                error=error_msg,
            )
            await record_tool_audit(
                tool_name=self.name,
                status=status,
                latency_ms=latency_ms,
                input_payload=raw_payload,
                output_payload=output_dict,
                user_id=context.user_id,
                conversation_id=context.conversation_id,
                request_id=context.request_id,
                idempotency_key=idempotency_key,
                error_message=error_msg,
                session=context.session,
            )

        if result is None:
            raise ToolError(
                f"Tool '{self.name}' terminated without a valid output", retryable=False
            )
        return result
