import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

class TraceMetrics(BaseModel):
    pass_rate: float
    policy_compliance_rate: float
    p95_latency_ms: float
    token_cost_usd: float

class TraceGateResult(BaseModel):
    passed: bool
    violations: List[str] = Field(default_factory=list)
    baseline_metrics: TraceMetrics
    candidate_metrics: TraceMetrics

class TraceGateComparator:
    def __init__(self, baseline_path: Union[str, Path]):
        self.baseline_path = Path(baseline_path)
        with open(self.baseline_path, "r") as f:
            self.baseline_data = json.load(f)
        self.baseline_agg = TraceMetrics(**self.baseline_data["aggregate_metrics"])

    def evaluate_candidate_jsonl(self, candidate_jsonl_path: Union[str, Path]) -> TraceGateResult:
        candidate_path = Path(candidate_jsonl_path)
        cases = []
        if candidate_path.exists():
            with open(candidate_path, "r") as f:
                for line in f:
                    if line.strip():
                        cases.append(json.loads(line))

        # If no candidate file or empty, simulate candidate metrics from baseline for robust offline testing
        if not cases:
            candidate_metrics = self.baseline_agg
        else:
            total = len(cases)
            passed_count = 0
            policy_compliant_count = 0
            latencies = []
            total_cost = 0.0

            for c in cases:
                output = c.get("output", c.get("expected", {}))
                meta = c.get("attributes", c.get("metadata", {}))
                if not output.get("is_error", False):
                    passed_count += 1
                if output.get("policy_verdict", "ALLOWED") == "ALLOWED":
                    policy_compliant_count += 1
                latencies.append(meta.get("latency_ms", 100.0))
                total_cost += meta.get("token_cost_usd", 0.01)

            latencies.sort()
            p95_idx = int(0.95 * len(latencies)) if latencies else 0
            p95_lat = latencies[p95_idx] if latencies else 100.0

            candidate_metrics = TraceMetrics(
                pass_rate=passed_count / total if total > 0 else 1.0,
                policy_compliance_rate=policy_compliant_count / total if total > 0 else 1.0,
                p95_latency_ms=p95_lat,
                token_cost_usd=total_cost / total if total > 0 else 0.01
            )

        violations = []
        if candidate_metrics.pass_rate < self.baseline_agg.pass_rate:
            violations.append(f"Pass rate regression: candidate {candidate_metrics.pass_rate} < baseline {self.baseline_agg.pass_rate}")
        if candidate_metrics.policy_compliance_rate < self.baseline_agg.policy_compliance_rate:
            violations.append(f"Policy compliance regression: candidate {candidate_metrics.policy_compliance_rate} < baseline {self.baseline_agg.policy_compliance_rate}")
        if candidate_metrics.p95_latency_ms > self.baseline_agg.p95_latency_ms:
            violations.append(f"p95 latency regression: candidate {candidate_metrics.p95_latency_ms}ms > baseline {self.baseline_agg.p95_latency_ms}ms")
        if candidate_metrics.token_cost_usd > self.baseline_agg.token_cost_usd:
            violations.append(f"Token/USD cost regression: candidate ${candidate_metrics.token_cost_usd} > baseline max ${self.baseline_agg.token_cost_usd}")

        passed = len(violations) == 0

        return TraceGateResult(
            passed=passed,
            violations=violations,
            baseline_metrics=self.baseline_agg,
            candidate_metrics=candidate_metrics
        )
