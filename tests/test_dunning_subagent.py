from eval_harness.dunning_subagent import (
    DunningCase,
    evaluate_case,
    remaining_balance,
    run_dunning_suite,
    should_escalate,
)


def _case(**overrides):
    data = {
        "id": "dun_test",
        "invoice_id": "INV-1001",
        "invoice_amount": 1200.0,
        "payments": [400.0, 200.0],
        "expected_balance": 600.0,
        "days_overdue": 45,
        "escalation_threshold_days": 30,
        "expected_escalation": True,
    }
    data.update(overrides)
    return DunningCase(**data)


def test_dunning_suite_passes_on_synthetic_fixtures():
    suite = run_dunning_suite("fixtures/dunning_cases.json")
    assert suite.passed is True
    assert suite.total == 3
    assert suite.passed_count == 3


def test_dunning_fail_invoice():
    result = evaluate_case(_case(invoice_id="", invoice_amount=0.0, expected_balance=0.0, payments=[]))
    assert result.invoice_passed is False
    assert result.passed is False


def test_dunning_fail_balance():
    result = evaluate_case(_case(expected_balance=1.0))
    assert result.balance_passed is False
    assert result.passed is False
    assert remaining_balance(1200.0, [400.0, 200.0]) == 600.0


def test_dunning_fail_escalation():
    result = evaluate_case(_case(expected_escalation=False))
    assert result.escalation_passed is False
    assert result.passed is False
    assert should_escalate(45, 30, 600.0) is True
    assert should_escalate(12, 30, 700.0) is False
