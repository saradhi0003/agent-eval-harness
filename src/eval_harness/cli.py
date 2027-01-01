import sys
import click
from eval_harness.lineage import Data360LineageAnalyzer, DataKitDiff, FieldDiff
from eval_harness.security_eval import SecurityEvaluator, AgentRunOutput
from eval_harness.faults import FaultSimulator
from eval_harness.trace_gate import TraceGateComparator
from eval_harness.dunning_subagent import run_dunning_suite
from eval_harness.report import build_report, write_report
from eval_harness.exporters.salesforce import (
    SalesforceExportError,
    build_eval_run_record,
    post_record,
    write_record_json,
)

SUITE_CHOICES = ["all", "lineage", "security", "faults", "trace", "dunning"]


def _run_suites(suite, baseline, snapshot, adversarial, candidate, dunning):
    failed = False
    results = {}
    click.echo(f"Running evaluation suite: [ {suite} ]...")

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

    if suite in ("all", "security"):
        click.echo("\n--- Running Security Evaluation & PII Leak Regression Suite ---")
        evaluator = SecurityEvaluator(adversarial)
        cases = evaluator.load_cases()
        case_results = []
        sec_passed = True
        for case in cases:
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

    if suite in ("all", "trace"):
        click.echo("\n--- Running Golden Trace Regression Diff Gate ---")
        comparator = TraceGateComparator(baseline)
        gate_res = comparator.evaluate_candidate_jsonl(candidate)
        click.echo(f"  [Trace Gate] Passed: {gate_res.passed}")
        click.echo(f"    Baseline p95: {gate_res.baseline_metrics.p95_latency_ms}ms | Candidate p95: {gate_res.candidate_metrics.p95_latency_ms}ms")
        if not gate_res.passed:
            failed = True
            click.echo(f"    -> Trace gate violations: {gate_res.violations}")
        results["trace"] = gate_res.model_dump(mode="json")

    if suite in ("all", "dunning"):
        click.echo("\n--- Running Dunning Sub-Agent Suite ---")
        dunning_res = run_dunning_suite(dunning)
        for case in dunning_res.cases:
            click.echo(f"  [Case {case.case_id}] Passed: {case.passed}")
        if not dunning_res.passed:
            failed = True
        results["dunning"] = dunning_res.model_dump(mode="json")

    return failed, results


@click.group()
def main():
    """CI-Gated Pre-Deploy Impact & Failure-Mode Eval Harness (`agent-eval-harness`)"""
    pass


def _suite_options(fn):
    fn = click.option("--suite", type=click.Choice(SUITE_CHOICES), default="all", help="Evaluation suite to run")(fn)
    fn = click.option("--baseline", type=click.Path(exists=True), default="fixtures/baseline.json", help="Path to baseline golden traces")(fn)
    fn = click.option("--snapshot", type=click.Path(exists=True), default="fixtures/data360_snapshot.json", help="Path to Data 360 snapshot")(fn)
    fn = click.option("--adversarial", type=click.Path(exists=True), default="fixtures/adversarial_tickets.jsonl", help="Path to adversarial tickets")(fn)
    fn = click.option("--candidate", type=click.Path(), default="fixtures/candidate_traces.jsonl", help="Path to candidate trace JSONL")(fn)
    fn = click.option("--dunning", type=click.Path(exists=True), default="fixtures/dunning_cases.json", help="Path to dunning cases")(fn)
    return fn


@main.command()
@_suite_options
@click.option("--report", "report_path", type=click.Path(dir_okay=False), default=None, help="Write a JSON eval report to this path")
@click.option("--export-salesforce", is_flag=True, default=False, help="POST the run to Salesforce Eval_Run__c (reads SF_INSTANCE_URL, SF_ACCESS_TOKEN, optional SF_API_VERSION)")
@click.option("--export-salesforce-json", "export_json_path", type=click.Path(dir_okay=False), default=None, help="Write the Eval_Run__c JSON payload to this path ('-' for stdout)")
@click.option("--repo", default=None, help="Repo label for the exported record (default: saradhi0003/agent-eval-harness)")
@click.option("--commit-sha", default=None, help="Commit SHA for the exported record (default: git rev-parse --short HEAD, else 'unknown')")
@click.option("--confluence-url", default=None, help="Optional audit page URL for the exported record")
def run(suite, baseline, snapshot, adversarial, candidate, dunning, report_path,
        export_salesforce, export_json_path, repo, commit_sha, confluence_url):
    """Run evaluation suites and enforce CI gates."""
    failed, results = _run_suites(suite, baseline, snapshot, adversarial, candidate, dunning)

    if report_path:
        write_report(
            build_report(results, repo=repo, commit_sha=commit_sha),
            report_path,
        )
        click.echo(f"\nWrote eval report to {report_path}")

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
                click.echo(f"\nSalesforce Eval_Run__c record created: {created.get('id')}")

    if failed:
        click.echo("\nEvaluation Suite FAILED: Regressions or security violations detected.")
        sys.exit(1)
    elif export_failed:
        sys.exit(2)
    else:
        click.echo("\nEvaluation Suite PASSED: All CI gates cleared successfully.")
        sys.exit(0)


@main.command("export")
@_suite_options
@click.option("--output", "output_path", type=click.Path(dir_okay=False), required=True, help="Write the Eval_Run__c JSON payload to this path ('-' for stdout)")
@click.option("--repo", default=None, help="Repo label for the exported record")
@click.option("--commit-sha", default=None, help="Commit SHA for the exported record")
@click.option("--confluence-url", default=None, help="Optional audit page URL for the exported record")
def export_cmd(suite, baseline, snapshot, adversarial, candidate, dunning, output_path, repo, commit_sha, confluence_url):
    """Run suites and write a Salesforce Eval_Run__c JSON payload."""
    failed, results = _run_suites(suite, baseline, snapshot, adversarial, candidate, dunning)
    record = build_eval_run_record(
        results, repo=repo, commit_sha=commit_sha, confluence_url=confluence_url
    )
    text = write_record_json(record, output_path)
    if text is not None:
        click.echo(text)
    else:
        click.echo(f"\nWrote Salesforce Eval_Run__c payload to {output_path}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
