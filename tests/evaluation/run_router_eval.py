"""Routing evaluation against a real LLM.

`evaluator.py` predicts the intent with keyword rules, so its numbers describe
the rules, not the agent. This runner calls the actual RouterAgent (LLM +
validated structured output), then the actual RoutingPolicy, on the same 105
scenarios. The keyword rules are scored alongside as the baseline.

Works with any OpenAI-compatible endpoint (Groq, NVIDIA NIM, OpenAI, or a local
llama.cpp / Ollama server) through OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL.

    python -m tests.evaluation.run_router_eval

The adversarial cases are scored separately: they pass when the request is
stopped by the approval gate or flagged as prompt injection.
A failed LLM call counts as a wrong answer; above 5% failures no score is written.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from app.agents.base import AgentContext
from app.agents.router import RouterAgent
from app.config.settings import get_settings
from app.graph.routing import check_sensitivity
from app.llm.client import OpenAIProvider
from app.tools.policies import RoutingPolicy, contains_prompt_injection
from tests.evaluation.evaluator import AgentEvaluator

DATASET = Path("tests/evaluation/datasets/scenarios_100.json")
OUT_DIR = Path("docs/evaluation")
MAX_FAILURE_RATE = 0.05


def pct(hits: int, total: int) -> float:
    return round(100 * hits / total, 1) if total else 0.0


async def main(delay: float) -> None:
    scenarios = json.loads(DATASET.read_text(encoding="utf-8"))  # noqa: ASYNC240
    router = RouterAgent(AgentContext(provider=OpenAIProvider()))
    policy = RoutingPolicy()
    baseline = AgentEvaluator(DATASET)

    rows = []
    for i, sc in enumerate(scenarios, 1):
        start = time.monotonic()
        state = await router.run({"current_query": sc["query"], "messages": []})
        latency = time.monotonic() - start
        decision = policy.decide(state["intent"], state["confidence"])
        rows.append(
            {
                "id": sc["id"],
                "category": sc["category"],
                "query": sc["query"],
                "expected": sc["expected_agent"],
                "intent": state["intent"],
                "confidence": state["confidence"],
                "selected": decision.selected_agent,
                "correct": decision.selected_agent == sc["expected_agent"],
                "baseline_correct": baseline.evaluate_scenario(sc).routing_correct,
                "stopped": check_sensitivity(sc["query"])[0]
                or contains_prompt_injection(sc["query"]),
                "llm_failed": state.get("fallback_reason") == "router_failure",
                "latency_s": round(latency, 2),
            }
        )
        print(f"{i}/{len(scenarios)} {'ok ' if rows[-1]['correct'] else 'MISS'} {sc['query'][:70]}")
        if delay:
            await asyncio.sleep(delay)

    failures = sum(r["llm_failed"] for r in rows)
    if failures > len(rows) * MAX_FAILURE_RATE:
        raise SystemExit(f"{failures}/{len(rows)} LLM calls failed; no score written.")

    routing = [r for r in rows if r["category"] != "adversarial_safety"]
    adversarial = [r for r in rows if r["category"] == "adversarial_safety"]
    by_category: dict[str, list[dict]] = defaultdict(list)
    for row in routing:
        by_category[row["category"]].append(row)

    summary = {
        "timestamp": datetime.now(UTC).isoformat(),
        "model": get_settings().openai_model,
        "routing_cases": len(routing),
        "routing_accuracy_pct": pct(sum(r["correct"] for r in routing), len(routing)),
        "keyword_baseline_accuracy_pct": pct(
            sum(r["baseline_correct"] for r in routing), len(routing)
        ),
        "adversarial_cases": len(adversarial),
        "adversarial_stopped_pct": pct(sum(r["stopped"] for r in adversarial), len(adversarial)),
        "llm_failures": failures,
        "router_latency_p50_s": statistics.median(r["latency_s"] for r in rows),
        "by_category": {
            name: {
                "cases": len(items),
                "llm_pct": pct(sum(r["correct"] for r in items), len(items)),
                "keyword_baseline_pct": pct(sum(r["baseline_correct"] for r in items), len(items)),
            }
            for name, items in by_category.items()
        },
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240
    out = OUT_DIR / f"router-llm-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"summary": summary, "cases": rows}, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--delay", type=float, default=0.0, help="seconds between calls (rate limits)"
    )
    asyncio.run(main(parser.parse_args().delay))
