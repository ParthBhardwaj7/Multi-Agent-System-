"""Unit tests for the RobustTool execution framework."""

import asyncio

import pytest
from pydantic import BaseModel, Field

from app.core.errors import AuthorizationError, ToolError, ToolValidationError
from app.tools.base import _LOCAL_IDEMPOTENCY_CACHE, RobustTool, ToolContext


class DummyInput(BaseModel):
    query: str = Field(min_length=2)
    count: int = Field(default=1, ge=1, le=10)


class DummyOutput(BaseModel):
    result: str
    status: str = "ok"


class FlakyTool(RobustTool[DummyInput, DummyOutput]):
    name = "flaky_tool"
    args_schema = DummyInput
    return_schema = DummyOutput
    timeout_seconds = 1.0
    max_retries = 2
    idempotent = True

    def __init__(self, failures_before_success: int = 0) -> None:
        self.attempts = 0
        self.failures_before_success = failures_before_success

    async def _execute_impl(self, context: ToolContext, validated_input: DummyInput) -> DummyOutput:
        self.attempts += 1
        if self.attempts <= self.failures_before_success:
            raise ToolError("transient network hiccup", retryable=True)
        return DummyOutput(result=f"processed:{validated_input.query}:{validated_input.count}")


class SlowTool(RobustTool[DummyInput, DummyOutput]):
    name = "slow_tool"
    args_schema = DummyInput
    return_schema = DummyOutput
    timeout_seconds = 0.1
    max_retries = 0

    async def _execute_impl(self, context: ToolContext, validated_input: DummyInput) -> DummyOutput:
        await asyncio.sleep(0.5)
        return DummyOutput(result="too_late")


class RestrictedTool(RobustTool[DummyInput, DummyOutput]):
    name = "restricted_tool"
    args_schema = DummyInput
    return_schema = DummyOutput
    allowed_roles = {"admin", "analyst"}

    async def _execute_impl(self, context: ToolContext, validated_input: DummyInput) -> DummyOutput:
        return DummyOutput(result="authorized")


@pytest.fixture(autouse=True)
def clear_idempotency_cache():
    _LOCAL_IDEMPOTENCY_CACHE.clear()
    yield
    _LOCAL_IDEMPOTENCY_CACHE.clear()


@pytest.mark.asyncio
async def test_input_validation_failure():
    tool = FlakyTool()
    ctx = ToolContext(user_id="u1", user_role="user")
    # Query length < 2 fails validation
    with pytest.raises(ToolValidationError):
        await tool.run(ctx, {"query": "x", "count": 1})


@pytest.mark.asyncio
async def test_retry_on_transient_failure():
    tool = FlakyTool(failures_before_success=2)
    ctx = ToolContext(user_id="u1", user_role="user")
    res = await tool.run(ctx, DummyInput(query="hello", count=3))
    assert res.result == "processed:hello:3"
    assert tool.attempts == 3  # 2 failed attempts + 1 successful attempt


@pytest.mark.asyncio
async def test_timeout_enforcement():
    tool = SlowTool()
    ctx = ToolContext(user_id="u1", user_role="user")
    with pytest.raises(ToolError) as exc_info:
        await tool.run(ctx, DummyInput(query="slow_query", count=1))
    assert "timed out" in str(exc_info.value)


@pytest.mark.asyncio
async def test_rbac_permission_enforcement():
    tool = RestrictedTool()
    unauth_ctx = ToolContext(user_id="u1", user_role="user")
    auth_ctx = ToolContext(user_id="u2", user_role="admin")

    # Regular user is rejected
    with pytest.raises(AuthorizationError):
        await tool.run(unauth_ctx, DummyInput(query="secret", count=1))

    # Admin is accepted
    res = await tool.run(auth_ctx, DummyInput(query="secret", count=1))
    assert res.result == "authorized"


@pytest.mark.asyncio
async def test_idempotency_caching():
    tool = FlakyTool(failures_before_success=0)
    ctx = ToolContext(user_id="u1", user_role="user")

    inp = DummyInput(query="deterministic", count=2)
    first_res = await tool.run(ctx, inp)
    assert first_res.result == "processed:deterministic:2"
    assert tool.attempts == 1

    # Second call with identical input and user should be served from cache without re-executing
    second_res = await tool.run(ctx, inp)
    assert second_res.result == "processed:deterministic:2"
    assert tool.attempts == 1  # attempts not incremented
