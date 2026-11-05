"""CLI benchmark runner for the Agent Evaluation Framework and A/B Memory Experiment."""

import argparse
from pathlib import Path

from tests.evaluation.evaluator import AgentEvaluator


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Agent Orchestrator Evaluation Suite")
    parser.add_argument(
        "--dataset",
        type=str,
        default="tests/evaluation/datasets/scenarios_100.json",
        help="Path to scenarios JSON dataset",
    )
    parser.add_argument(
        "--ab-memory",
        action="store_true",
        default=True,
        help="Run A/B experiment comparing memory enabled vs memory disabled",
    )
    parser.add_argument(
        "--output-report",
        type=str,
        default="tests/evaluation/evaluation_report.md",
        help="Path to output markdown report",
    )
    args = parser.parse_args()

    evaluator = AgentEvaluator(args.dataset)
    print("\n=======================================================")
    print("[EVAL] RUNNING MULTI-AGENT EVALUATION BENCHMARK")
    print(f"Dataset: {args.dataset}")
    print("=======================================================\n")

    # Arm A: Memory Enabled
    report_mem_on = evaluator.run_benchmark(memory_enabled=True)
    ci_low, ci_high = report_mem_on.task_success_ci95
    print(f"[OK] Evaluated {report_mem_on.total_scenarios} scenarios (Memory: ENABLED)")
    print(f"   Task Success Rate:        {report_mem_on.task_success_rate * 100:.1f}% (95% CI: [{ci_low*100:.1f}%, {ci_high*100:.1f}%])")
    print(f"   Routing Accuracy:         {report_mem_on.routing_accuracy * 100:.1f}%")
    print(f"   Tool Selection Accuracy:  {report_mem_on.tool_selection_accuracy * 100:.1f}%")
    print(f"   Tool Execution Success:   {report_mem_on.tool_execution_success_rate * 100:.1f}%")
    print(f"   Avg Steps per Task:       {report_mem_on.avg_steps_per_task} nodes")
    print(f"   Total Tokens Consumed:    {report_mem_on.total_tokens:,} (${report_mem_on.total_cost_usd:.4f})")
    print(f"   Local Overhead (p50/p90): {report_mem_on.orchestration_overhead_p50_ms:.1f}ms / {report_mem_on.orchestration_overhead_p90_ms:.1f}ms")
    print(f"   Est. Live E2E (p50/p90):  {report_mem_on.estimated_live_p50_ms:.1f}ms / {report_mem_on.estimated_live_p90_ms:.1f}ms\n")

    report_markdown = report_mem_on.to_markdown("Agent Evaluation Suite - Benchmark Results (Memory: ON)")

    if args.ab_memory:
        print("[EXP] RUNNING A/B EXPERIMENT: MEMORY ENABLED vs MEMORY DISABLED")
        report_mem_off = evaluator.run_benchmark(memory_enabled=False)
        print(f"   [Memory OFF] Task Success: {report_mem_off.task_success_rate * 100:.1f}% | Tokens: {report_mem_off.total_tokens:,}")
        print(f"   [Memory ON ] Task Success: {report_mem_on.task_success_rate * 100:.1f}% | Tokens: {report_mem_on.total_tokens:,}")

        token_diff = report_mem_on.total_tokens - report_mem_off.total_tokens
        ab_section = [
            "",
            "---",
            "## A/B Experiment: Memory Enabled vs Memory Disabled",
            "| Dimension | Memory Enabled | Memory Disabled | Difference / Impact |",
            "| :--- | :--- | :--- | :--- |",
            f"| **Task Success Rate** | **{report_mem_on.task_success_rate * 100:.1f}%** | {report_mem_off.task_success_rate * 100:.1f}% | Preserves conversation context |",
            f"| **Routing Accuracy** | {report_mem_on.routing_accuracy * 100:.1f}% | {report_mem_off.routing_accuracy * 100:.1f}% | Neutral / Stable |",
            f"| **Tool Selection Acc** | {report_mem_on.tool_selection_accuracy * 100:.1f}% | {report_mem_off.tool_selection_accuracy * 100:.1f}% | Neutral / Stable |",
            f"| **Total Tokens** | {report_mem_on.total_tokens:,} | {report_mem_off.total_tokens:,} | +{token_diff:,} context tokens |",
            f"| **Total Cost (USD)** | ${report_mem_on.total_cost_usd:.5f} | ${report_mem_off.total_cost_usd:.5f} | +${report_mem_on.total_cost_usd - report_mem_off.total_cost_usd:.5f} |",
            f"| **Local Overhead p50** | {report_mem_on.orchestration_overhead_p50_ms:.1f}ms | {report_mem_off.orchestration_overhead_p50_ms:.1f}ms | Minimal overhead |",
            f"| **Est. Live E2E p50** | {report_mem_on.estimated_live_p50_ms:.1f}ms | {report_mem_off.estimated_live_p50_ms:.1f}ms | Includes LLM + tool network time |",
        ]
        report_markdown += "\n".join(ab_section)

    out_file = Path(args.output_report)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(report_markdown, encoding="utf-8")
    print(f"\n[REPORT] Detailed Benchmark Report saved to: {out_file}\n")


if __name__ == "__main__":
    main()
