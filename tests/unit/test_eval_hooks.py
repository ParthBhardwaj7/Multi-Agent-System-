"""Tests for EvalForge evaluation hooks in Multi-Agent-System."""

import pytest
from app.eval_hooks import is_eval_hooks_enabled
from app.eval_hooks.node_trace import extract_node_trace


def test_eval_hooks_flag_detection(monkeypatch):
    monkeypatch.delenv("EVAL_HOOKS_ENABLED", raising=False)
    assert not is_eval_hooks_enabled()

    monkeypatch.setenv("EVAL_HOOKS_ENABLED", "true")
    assert is_eval_hooks_enabled()

    monkeypatch.setenv("EVAL_HOOKS_ENABLED", "0")
    assert not is_eval_hooks_enabled()


def test_node_trace_extraction():
    fake_state = {
        "current_query": "What are the latest store sales?",
        "intent": "database",
        "confidence": 0.95,
        "selected_agent": "database",
        "routed_to_specialist": True,
        "fallback_reason": None,
        "specialist_result": {
            "agent": "database",
            "status": "ok",
            "payload": {"table": "sales", "rows": [{"total": 500}]},
            "latency_ms": 12.5,
        },
        "final_response": "The latest sales total is $500.",
    }

    steps = extract_node_trace(fake_state)
    assert len(steps) >= 3

    router_step = steps[0]
    assert router_step["node"] == "router"
    assert router_step["output"]["intent"] == "database"
    assert router_step["router_confidence"] == 0.95
    assert not router_step["fallback_used"]

    policy_step = steps[1]
    assert policy_step["node"] == "policy"
    assert policy_step["output"]["selected_agent"] == "database"

    db_step = steps[2]
    assert db_step["node"] == "database"
    assert any(tc["tool"] == "database_query" for tc in db_step["tool_calls"])


def test_thread_id_isolation():
    from app.services.chat import ChatService
    from unittest.mock import MagicMock

    # Verify that ChatService passes the explicit thread_id to graph execution
    mock_graph = MagicMock()
    mock_session = MagicMock()
    service = ChatService(graph=mock_graph, session=mock_session)

    config_normal = service._graph_config("thread_1", None)
    config_custom = service._graph_config("eval_thread_item_42", None)

    assert config_normal["configurable"]["thread_id"] == "thread_1"
    assert config_custom["configurable"]["thread_id"] == "eval_thread_item_42"
    assert config_normal["configurable"]["thread_id"] != config_custom["configurable"]["thread_id"]
