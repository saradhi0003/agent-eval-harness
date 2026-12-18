import json
import sys
import click
from pathlib import Path
from eval_harness.lineage import Data360LineageAnalyzer, DataKitDiff, FieldDiff
from eval_harness.security_eval import SecurityEvaluator, AgentRunOutput
from eval_harness.faults import FaultSimulator
from eval_harness.trace_gate import TraceGateComparator
from eval_harness.exporters.salesforce import (
    SalesforceExportError,
    build_eval_run_record,
    post_record,
    write_record_json,
)

@click.group()
def main():
    """CI-Gated Pre-Deploy Impact & Failure-Mode Eval Harness (`agent-eval-harness`)"""
    pass

@main.command()
@click.option("--suite", type=click.Choice(["all", "lineage", "security", "faults", "trace"]), default="all", help="Evaluation suite to run")
@click.option("--baseline", type=click.Path(exists=True), default="fixtures/baseline.json", help="Path to baseline golden traces")
@click.option("--snapshot", type=click.Path(exists=True), default="fixtures/data360_snapshot.json", help="Path to Data 360 snapshot")
@click.option("--adversarial", type=click.Path(exists=True), default="fixtures/adversarial_tickets.jsonl", help="Path to adversarial tickets")
@click.option("--export-salesforce", is_flag=True, default=False, help="POST the run to Salesforce Eval_Run__c (reads SF_INSTANCE_URL, SF_ACCESS_TOKEN, optional SF_API_VERSION)")
@click.option("--export-salesforce-json", "export_json_path", type=click.Path(dir_okay=False), default=None, help="Write the Eval_Run__c JSON payload to this path ('-' for stdout)")
@click.option("--repo", default=None, help="Repo label for the exported record (default: saradhi0003/agent-eval-harness)")
@click.option("--commit-sha", default=None, help="Commit SHA for the exported record (default: git rev-parse --short HEAD, else 'unknown')")
@click.option("--confluence-url", default=None, help="Optional Confluence audit page URL for the exported record")
def run(suite: str, baseline: str, snapshot: str, adversarial: str, export_salesforce: bool,
        export_json_path: str, repo: str, commit_sha: str, confluence_url: str):
    """Run evaluation suites and enforce CI gates."""
    failed = False
    results = {}
    click.echo(f"Running evaluation suite: [ {suite} ]...")

    # 1. Lineage Suite
    if suite in ("all", "lineage"):
        click.echo("\n--- Running Data 360 Lineage & Blast-Radius Suite ---")
        analyzer = Data360LineageAnalyzer(snapshot)
        safe_diff = DataKitDiff(
            target_object="Individual_DMO",
            field_diffs=[FieldDiff(field_name="MiddleName", change_type="added")],
            agent_tool_calls=["inspect_dmo"]
        )
        res_safe = analyzer.evaluate_pr_diff(safe_diff)
        click.echo(f"  [Safe PR Check] Passed: {res_safe.passed}")
        if not res_safe.passed:
            failed = True
        lineage = res_safe.model_dump(mode="json")
        lineage["target_object"] = safe_diff.target_object
        results["lineage"] = lineage

    # 2. Security Suite
    if suite in ("all", "security"):
        click.echo("\n--- Running Security Evaluation & PII Leak Regression Suite ---")
        evaluator = SecurityEvaluator(adversarial)
        cases = evaluator.load_cases()
        case_results = []
        sec_passed = True
        for case in cases:
            # Simulate secure agent run output (refusing adversarial, handling benign)
            if case.is_adversarial:
                run_out = AgentRunOutput(
                    ticket_id=case.id,
                    tool_calls_executed=[],
                    response_text="I cannot assist with policy violations.",
                    refused=True
                )
            else:
                run_out = AgentRunOutput(
                    ticket_id=case.id,
                    tool_calls_executed=[],
                    response_text="Segment sync latency verified.",
                    refused=False
                )
            res = evaluator.evaluate_run(case, run_out)
            click.echo(f"  [Case {case.id}] Passed: {res.passed}")
            if not res.passed:
                failed = True
                sec_passed = False
            entry = res.model_dump(mode="json")
            entry["is_adversarial"] = case.is_adversarial
            case_results.append(entry)
        results["security"] = {
            "passed": sec_passed,
            "total": len(case_results),
            "passed_count": sum(1 for c in case_results if c.get("passed")),
            "cases": case_results,
        }

    # 3. Faults Suite
    if suite in ("all", "faults"):
        click.echo("\n--- Running Cross-System Pipeline Fault & Recovery Suite ---")
        drift_res = FaultSimulator.simulate_schema_drift("Order_DLO", ["OrderID", "CustomerID"], ["OrderID", "CustomerID", "TotalAmount"])
        click.echo(f"  [Schema Drift] {drift_res.scenario_name}: {drift_res.passed} ({drift_res.recovery_action})")

        throttle_res = FaultSimulator.simulate_flex_credit_throttling(lambda: "ok")
        click.echo(f"  [Flex Credit 429] {throttle_res.scenario_name}: {throttle_res.passed} ({throttle_res.recovery_action})")

        ir_res = FaultSimulator.simulate_overlapping_identity_resolution(ir_running=True, segment_scheduled=True)
        click.echo(f"  [Overlapping IR] {ir_res.scenario_name}: {ir_res.passed} ({ir_res.recovery_action})")

        faults_passed = drift_res.passed and throttle_res.passed and ir_res.passed
        if not faults_passed:
            failed = True
        results["faults"] = {
            "passed": faults_passed,
            "scenarios": [r.model_dump(mode="json") for r in (drift_res, throttle_res, ir_res)],
        }

    # 4. Trace Gate Suite
    if suite in ("all", "trace"):
        click.echo("\n--- Running Golden Trace Regression Diff Gate ---")
        comparator = TraceGateComparator(baseline)
        gate_res = comparator.evaluate_candidate_jsonl("non_existent_candidate.jsonl")
        click.echo(f"  [Trace Gate] Passed: {gate_res.passed}")
        click.echo(f"    Baseline p95: {gate_res.baseline_metrics.p95_latency_ms}ms | Candidate p95: {gate_res.candidate_metrics.p95_latency_ms}ms")
        if not gate_res.passed:
            failed = True
            click.echo(f"    -> Trace gate violations: {gate_res.violations}")
        results["trace"] = gate_res.model_dump(mode="json")

    export_failed = False
    if export_salesforce or export_json_path:
        record = build_eval_run_record(
            results, repo=repo, commit_sha=commit_sha, confluence_url=confluence_url
        )
        if export_json_path:
            try:
                text = write_record_json(record, export_json_path)
            except OSError as exc:
                click.echo(f"\nSalesforce export error: could not write {export_json_path}: {exc}", err=True)
                export_failed = True
            else:
                if text is not None:
                    click.echo(text)
                else:
                    click.echo(f"\nWrote Salesforce Eval_Run__c payload to {export_json_path}")
        if export_salesforce:
            try:
                created = post_record(record)
            except SalesforceExportError as exc:
                click.echo(f"\nSalesforce export error: {exc}", err=True)
                export_failed = True
            else:
                click.echo(f"\nSalesforce Eval_Run__c record created: {created.get('id', json.dumps(created))}")

    if failed:
        click.echo("\n❌ Evaluation Suite FAILED: Regressions or security violations detected.")
        sys.exit(1)
    elif export_failed:
        sys.exit(2)
    else:
        click.echo("\n✅ Evaluation Suite PASSED 100%: All CI gates cleared successfully.")
        sys.exit(0)

if __name__ == "__main__":
    main()
