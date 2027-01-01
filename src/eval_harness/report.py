"""Write a JSON eval report from suite results."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from eval_harness.exporters.salesforce import detect_commit_sha, utc_timestamp

DEFAULT_REPO = "saradhi0003/agent-eval-harness"


def build_report(
    suite_results: Mapping[str, Any],
    *,
    repo: Optional[str] = None,
    commit_sha: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    ran = [name for name, value in suite_results.items() if isinstance(value, dict)]
    gate_passed = bool(ran) and all(bool(suite_results[name].get("passed")) for name in ran)
    return {
        "harness": "agent-eval-harness",
        "repo": repo or DEFAULT_REPO,
        "commit_sha": commit_sha or detect_commit_sha(),
        "generated_at": timestamp or utc_timestamp(),
        "overall_status": "PASS" if gate_passed else "FAIL",
        "gate_passed": gate_passed,
        "suites": dict(suite_results),
        "notes": [
            "Synthetic fixtures only. No live Data 360, Salesforce, or billing mutations.",
            "Default CLI security cases use simulated agent outputs (refuse adversarial, answer benign).",
            "All gate decisions are deterministic: allowlists, regex PII checks, schema diffs, and metric thresholds.",
        ],
    }


def write_report(report: Mapping[str, Any], path: str) -> None:
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
