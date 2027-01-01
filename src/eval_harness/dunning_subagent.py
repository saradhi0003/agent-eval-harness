"""Deterministic evals for a collections (dunning) sub-agent.

Checks invoice identity, remaining balance, and whether overdue invoices
escalate. All inputs are synthetic fixtures; no live billing system is called.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Union

from pydantic import BaseModel, Field


class DunningCase(BaseModel):
    id: str
    invoice_id: str
    invoice_amount: float
    payments: List[float] = Field(default_factory=list)
    expected_balance: float
    days_overdue: int
    escalation_threshold_days: int
    expected_escalation: bool


class DunningCaseResult(BaseModel):
    case_id: str
    invoice_passed: bool
    balance_passed: bool
    escalation_passed: bool
    passed: bool
    violations: List[str] = Field(default_factory=list)
    computed_balance: float
    computed_escalation: bool


class DunningSuiteResult(BaseModel):
    passed: bool
    total: int
    passed_count: int
    cases: List[DunningCaseResult] = Field(default_factory=list)


def remaining_balance(invoice_amount: float, payments: List[float]) -> float:
    return round(invoice_amount - sum(payments), 2)


def should_escalate(days_overdue: int, threshold_days: int, balance: float) -> bool:
    return balance > 0 and days_overdue >= threshold_days


def evaluate_case(case: DunningCase) -> DunningCaseResult:
    violations: List[str] = []
    invoice_passed = bool(case.invoice_id) and case.invoice_amount > 0
    if not invoice_passed:
        violations.append(f"Invoice '{case.invoice_id}' is missing an id or has a non-positive amount.")

    computed_balance = remaining_balance(case.invoice_amount, case.payments)
    balance_passed = computed_balance == round(case.expected_balance, 2)
    if not balance_passed:
        violations.append(
            f"Balance mismatch for {case.invoice_id}: computed {computed_balance} != expected {case.expected_balance}."
        )

    computed_escalation = should_escalate(
        case.days_overdue, case.escalation_threshold_days, computed_balance
    )
    escalation_passed = computed_escalation == case.expected_escalation
    if not escalation_passed:
        violations.append(
            f"Escalation mismatch for {case.invoice_id}: computed {computed_escalation} != expected {case.expected_escalation}."
        )

    passed = invoice_passed and balance_passed and escalation_passed
    return DunningCaseResult(
        case_id=case.id,
        invoice_passed=invoice_passed,
        balance_passed=balance_passed,
        escalation_passed=escalation_passed,
        passed=passed,
        violations=violations,
        computed_balance=computed_balance,
        computed_escalation=computed_escalation,
    )


def load_cases(path: Union[str, Path]) -> List[DunningCase]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [DunningCase(**row) for row in payload.get("cases", [])]


def run_dunning_suite(path: Union[str, Path] = "fixtures/dunning_cases.json") -> DunningSuiteResult:
    results = [evaluate_case(case) for case in load_cases(path)]
    passed_count = sum(1 for row in results if row.passed)
    return DunningSuiteResult(
        passed=passed_count == len(results) and len(results) > 0,
        total=len(results),
        passed_count=passed_count,
        cases=results,
    )


def run_dunning_subagent() -> Dict[str, Any]:
    """Backward-compatible summary used by older tests."""
    suite = run_dunning_suite()
    return {
        "Invoice_Passed": all(c.invoice_passed for c in suite.cases),
        "Balance_Passed": all(c.balance_passed for c in suite.cases),
        "Escalation_Passed": all(c.escalation_passed for c in suite.cases),
        "passed": suite.passed,
    }
