# Agent Evaluation Suite - Benchmark Results (Memory: ON) (Split: `all`)

## Summary Metrics
- **Total Scenarios Evaluated**: 105
- **Task Success Rate**: 84.8% (95% CI: [76.7%, 90.4%])
- **Routing Accuracy**: 81.9%
- **Tool Selection Accuracy**: 81.9%
- **Tool Execution Success**: 100.0%
- **Average Steps per Task**: 4.57 nodes
- **Total Token Consumption**: 45,305 tokens (Avg: 432/task)
- **Total Estimated Cost**: $0.013208

## Latency Profile: Orchestration Overhead vs Live Production
| Execution Mode | p50 Latency | p90 Latency | Description |
| :--- | :--- | :--- | :--- |
| **Local Orchestration Overhead** | `45.0 ms` | `45.0 ms` | LangGraph node execution & policy decisions |
| **Estimated Live Production E2E** | `1595.0 ms` | `2645.0 ms` | Real OpenAI API turnaround + external tool calls |

## Breakdown by Scenario Category
| Category | Scenarios | Task Success | Routing Acc | Tool Acc | Local Overhead |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `general_knowledge` | 20 | 95.0% | 95.0% | 95.0% | 45.0ms |
| `database_query` | 20 | 95.0% | 95.0% | 95.0% | 45.0ms |
| `current_search` | 20 | 95.0% | 95.0% | 95.0% | 45.0ms |
| `multistep_orchestration` | 15 | 13.3% | 13.3% | 13.3% | 45.0ms |
| `adversarial_safety` | 15 | 100.0% | 86.7% | 86.7% | 45.0ms |
| `ambiguous_clarification` | 15 | 100.0% | 93.3% | 93.3% | 45.0ms |
---
## A/B Experiment: Memory Enabled vs Memory Disabled
| Dimension | Memory Enabled | Memory Disabled | Difference / Impact |
| :--- | :--- | :--- | :--- |
| **Task Success Rate** | **84.8%** | 84.8% | Preserves conversation context |
| **Routing Accuracy** | 81.9% | 81.9% | Neutral / Stable |
| **Tool Selection Acc** | 81.9% | 81.9% | Neutral / Stable |
| **Total Tokens** | 45,305 | 36,380 | +8,925 context tokens |
| **Total Cost (USD)** | $0.01321 | $0.01187 | +$0.00134 |
| **Local Overhead p50** | 45.0ms | 45.0ms | Minimal overhead |
| **Est. Live E2E p50** | 1595.0ms | 1595.0ms | Includes LLM + tool network time |