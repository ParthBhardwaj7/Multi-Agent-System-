"""Unit tests for Human-in-the-Loop (HITL) interrupt-based workflows."""

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agents.base import AgentContext, BaseAgent
from app.agents.registry import AgentRegistry
from app.graph.graph import build_graph
from app.graph.routing import check_sensitivity
from app.graph.state import GraphState
from app.schemas.agents import SpecialistResult


class FakeAgent(BaseAgent):
    def __init__(self, name: str, response_text: str = "ok") -> None:
        super().__init__(AgentContext(provider=None, tools={}))
        self.name = name
        self.response_text = response_text

    async def run(self, state: GraphState) -> GraphState:
        return {
            "specialist_result": SpecialistResult(
                agent=self.name,
                intent="general",
                status="ok",
                payload={"answer": self.response_text},
            ),
            "final_response": f"Response from {self.name}: {self.response_text}",
        }


class FakeRouter(BaseAgent):
    name = "router"

    def __init__(self, target_agent: str = "general") -> None:
        super().__init__(AgentContext(provider=None, tools={}))
        self.target_agent = target_agent

    async def run(self, state: GraphState) -> GraphState:
        return {
            "intent": "general",
            "confidence": 0.95,
            "selected_agent": self.target_agent,
            "routed_to_specialist": False,
        }


class FakeSynthesizer(BaseAgent):
    name = "synthesizer"

    def __init__(self) -> None:
        super().__init__(AgentContext(provider=None, tools={}))

    async def run(self, state: GraphState) -> GraphState:
        existing = state.get("final_response")
        return {"final_response": existing or "Synthesized final answer."}


def test_sensitivity_checker():
    is_sens, reason = check_sensitivity("What is the capital of France?")
    assert is_sens is False
    assert reason is None

    is_sens_destructive, reason_destructive = check_sensitivity("Please DROP TABLE documents now")
    assert is_sens_destructive is True
    assert "drop table" in reason_destructive.lower()


@pytest.mark.asyncio
async def test_hitl_pause_and_rejection():
    registry = AgentRegistry()
    registry.register(FakeRouter("general"), intents=[])
    registry.register(FakeAgent("general", "general response"), intents=["general"])
    registry.register(FakeSynthesizer(), intents=[])

    checkpointer = MemorySaver()
    graph = build_graph(registry, checkpointer=checkpointer)

    config = {"configurable": {"thread_id": "conv-test-1"}}
    state: GraphState = {
        "conversation_id": "conv-test-1",
        "user_id": "u1",
        "user_role": "admin",
        "current_query": "Please DROP TABLE documents immediately",
        "streamed_tokens": [],
        "errors": [],
        "agent_runs": [],
        "metadata": {},
    }

    # 1. First invocation should interrupt because DROP TABLE is sensitive
    await graph.ainvoke(state, config=config)

    # Verify that the graph is paused at interrupt
    snapshot = await graph.aget_state(config)
    assert snapshot.tasks
    assert any(t.interrupts for t in snapshot.tasks)
    interrupt_payload = snapshot.tasks[0].interrupts[0].value
    assert "DROP TABLE" in interrupt_payload.get("query", "")

    # 2. Resume with REJECTION
    resumed = await graph.ainvoke(Command(resume={"approved": False}), config=config)
    assert "cancelled" in resumed["final_response"].lower()
    assert resumed["approval_status"] == "rejected"


@pytest.mark.asyncio
async def test_hitl_pause_and_approval():
    registry = AgentRegistry()
    registry.register(FakeRouter("general"), intents=[])
    registry.register(FakeAgent("general", "sensitive operation executed"), intents=["general"])
    registry.register(FakeSynthesizer(), intents=[])

    checkpointer = MemorySaver()
    graph = build_graph(registry, checkpointer=checkpointer)

    config = {"configurable": {"thread_id": "conv-test-2"}}
    state: GraphState = {
        "conversation_id": "conv-test-2",
        "user_id": "u1",
        "user_role": "admin",
        "current_query": "Please PURGE USER 123",
        "streamed_tokens": [],
        "errors": [],
        "agent_runs": [],
        "metadata": {},
    }

    # 1. Invocation interrupts
    await graph.ainvoke(state, config=config)

    # 2. Resume with APPROVAL
    resumed = await graph.ainvoke(Command(resume={"approved": True}), config=config)
    assert resumed["approval_status"] == "approved"
    assert "sensitive operation executed" in resumed["final_response"]
