"""Pytest evaluation test suite."""

import pytest

from tests.evaluation.evaluator import AgentEvaluator


@pytest.mark.evaluation
def test_full_evaluation_suite():
    evaluator = AgentEvaluator("tests/evaluation/datasets/scenarios_100.json")
    report = evaluator.run_benchmark(memory_enabled=True)

    assert report.total_scenarios >= 100
    assert report.task_success_rate >= 0.80
    assert report.routing_accuracy >= 0.80
    assert report.tool_execution_success_rate == 1.0
    assert report.total_tokens > 0
    assert report.total_cost_usd > 0.0
