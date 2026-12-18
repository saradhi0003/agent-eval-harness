import io
import json
import re
import urllib.error

import pytest
from click.testing import CliRunner

from eval_harness.cli import main
from eval_harness.exporters import salesforce as sf

ALL_FIELDS = {
    "Repo__c", "Commit_SHA__c", "Run_Timestamp__c", "Overall_Status__c", "Gate_Passed__c",
    "Lineage_Diff__c", "Injection_Checks__c", "Fault_Sim__c", "Trace_Regression__c", "Confluence_URL__c",
}
JSON_FIELDS = ["Lineage_Diff__c", "Injection_Checks__c", "Fault_Sim__c", "Trace_Regression__c"]

PASS_RESULTS = {
    "lineage": {"passed": True, "violations": [], "blast_radius": {"affected_dmo": ["Individual_DMO"]}},
    "security": {"passed": True, "total": 2, "passed_count": 2, "cases": []},
    "faults": {"passed": True, "scenarios": [{"scenario_name": "schema_drift", "passed": True}]},
    "trace": {"passed": True, "violations": []},
}


def test_payload_mapping_pass_all_fields():
    rec = sf.build_eval_run_record(
        PASS_RESULTS, repo="view-agentic-adsales", commit_sha="abc1234",
        confluence_url="https://example.atlassian.net/wiki/x/1", timestamp="2026-12-18T23:20:00Z",
    )
    assert set(rec) == ALL_FIELDS
    assert rec["Repo__c"] == "view-agentic-adsales"
    assert rec["Commit_SHA__c"] == "abc1234"
    assert rec["Run_Timestamp__c"] == "2026-12-18T23:20:00Z"
    assert rec["Overall_Status__c"] == "PASS"
    assert rec["Gate_Passed__c"] is True
    assert rec["Confluence_URL__c"] == "https://example.atlassian.net/wiki/x/1"
    assert json.loads(rec["Lineage_Diff__c"])["blast_radius"]["affected_dmo"] == ["Individual_DMO"]
    assert json.loads(rec["Fault_Sim__c"])["scenarios"][0]["scenario_name"] == "schema_drift"


def test_payload_mapping_fail_and_defaults(monkeypatch):
    monkeypatch.setattr(sf, "detect_commit_sha", lambda cwd=None: "unknown")
    results = dict(PASS_RESULTS, trace={"passed": False, "violations": ["p95 regression"]})
    rec = sf.build_eval_run_record(results)
    assert rec["Overall_Status__c"] == "FAIL"
    assert rec["Gate_Passed__c"] is False
    assert rec["Repo__c"] == "saradhi0003/agent-eval-harness"
    assert rec["Commit_SHA__c"] == "unknown"
    assert "Confluence_URL__c" not in rec
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", rec["Run_Timestamp__c"])
    assert json.loads(rec["Trace_Regression__c"])["violations"] == ["p95 regression"]


def test_partial_suite_marks_skipped():
    rec = sf.build_eval_run_record({"lineage": {"passed": True}})
    assert rec["Gate_Passed__c"] is True
    assert json.loads(rec["Injection_Checks__c"]) == {"skipped": True}


def test_json_fields_truncated_safely():
    big = {"passed": True, "blob": "x" * 50000}
    rec = sf.build_eval_run_record(dict(PASS_RESULTS, lineage=big))
    assert len(rec["Lineage_Diff__c"]) <= sf.MAX_JSON_CHARS
    assert json.loads(rec["Lineage_Diff__c"])["truncated"] is True


def test_cli_export_json_file_from_real_suite(tmp_path):
    out = tmp_path / "eval_run.json"
    res = CliRunner().invoke(main, ["run", "--suite", "all", "--export-salesforce-json", str(out),
                                   "--repo", "view-agentic-adsales"])
    assert res.exit_code == 0, res.output
    rec = json.loads(out.read_text())
    assert ALL_FIELDS - {"Confluence_URL__c"} <= set(rec)
    assert rec["Repo__c"] == "view-agentic-adsales"
    assert rec["Overall_Status__c"] == "PASS" and rec["Gate_Passed__c"] is True
    for f in JSON_FIELDS:
        assert isinstance(rec[f], str)
        assert json.loads(rec[f]).get("skipped") is not True
    assert json.loads(rec["Injection_Checks__c"])["total"] >= 1


def test_cli_export_json_stdout():
    res = CliRunner().invoke(main, ["run", "--suite", "lineage", "--export-salesforce-json", "-",
                                   "--commit-sha", "deadbee", "--confluence-url", "https://c.example/p"])
    assert res.exit_code == 0, res.output
    start = res.output.index("{")
    rec = json.JSONDecoder().raw_decode(res.output[start:])[0]
    assert rec["Commit_SHA__c"] == "deadbee"
    assert rec["Confluence_URL__c"] == "https://c.example/p"
    assert json.loads(rec["Fault_Sim__c"]) == {"skipped": True}


class _FakeResp:
    def __init__(self, body):
        self._body = body
    def read(self):
        return self._body
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def test_post_record_url_headers_body(monkeypatch):
    seen = {}
    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["method"] = req.get_method()
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["body"] = json.loads(req.data.decode())
        return _FakeResp(b'{"id":"a0X000000000001","success":true,"errors":[]}')
    monkeypatch.setattr(sf.urllib.request, "urlopen", fake_urlopen)
    rec = sf.build_eval_run_record(PASS_RESULTS, commit_sha="abc1234")
    out = sf.post_record(rec, env={"SF_INSTANCE_URL": "https://example.my.salesforce.com/", "SF_ACCESS_TOKEN": "tok"})
    assert out["id"] == "a0X000000000001"
    assert seen["url"] == "https://example.my.salesforce.com/services/data/v62.0/sobjects/Eval_Run__c"
    assert seen["method"] == "POST"
    assert seen["headers"]["authorization"] == "Bearer tok"
    assert seen["headers"]["content-type"] == "application/json"
    assert seen["body"] == rec


def test_post_record_custom_api_version(monkeypatch):
    seen = {}
    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        return _FakeResp(b'{"id":"x","success":true}')
    monkeypatch.setattr(sf.urllib.request, "urlopen", fake_urlopen)
    sf.post_record({}, env={"SF_INSTANCE_URL": "https://e.my.salesforce.com", "SF_ACCESS_TOKEN": "t", "SF_API_VERSION": "v61.0"})
    assert "/services/data/v61.0/sobjects/Eval_Run__c" in seen["url"]


@pytest.mark.parametrize("env,missing", [
    ({}, ["SF_INSTANCE_URL", "SF_ACCESS_TOKEN"]),
    ({"SF_INSTANCE_URL": "https://e.my.salesforce.com"}, ["SF_ACCESS_TOKEN"]),
    ({"SF_ACCESS_TOKEN": "t"}, ["SF_INSTANCE_URL"]),
])
def test_post_record_missing_env(monkeypatch, env, missing):
    monkeypatch.setattr(sf.urllib.request, "urlopen", lambda *a, **k: pytest.fail("network call"))
    with pytest.raises(sf.SalesforceExportError) as ei:
        sf.post_record({}, env=env)
    for m in missing:
        assert m in str(ei.value)


@pytest.mark.parametrize("code", [400, 401, 500])
def test_post_record_http_errors(monkeypatch, code):
    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, "err", {}, io.BytesIO(b'[{"errorCode":"X"}]'))
    monkeypatch.setattr(sf.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(sf.SalesforceExportError) as ei:
        sf.post_record({}, env={"SF_INSTANCE_URL": "https://e.my.salesforce.com", "SF_ACCESS_TOKEN": "t"})
    assert f"HTTP {code}" in str(ei.value)


def test_cli_export_salesforce_missing_env(monkeypatch):
    monkeypatch.delenv("SF_INSTANCE_URL", raising=False)
    monkeypatch.delenv("SF_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(sf.urllib.request, "urlopen", lambda *a, **k: pytest.fail("network call"))
    res = CliRunner().invoke(main, ["run", "--suite", "all", "--export-salesforce"])
    assert res.exit_code == 2
    assert "SF_INSTANCE_URL" in res.output and "SF_ACCESS_TOKEN" in res.output


def test_cli_export_salesforce_success_and_http_error(monkeypatch):
    monkeypatch.setenv("SF_INSTANCE_URL", "https://e.my.salesforce.com")
    monkeypatch.setenv("SF_ACCESS_TOKEN", "t")
    monkeypatch.setattr(sf.urllib.request, "urlopen",
                        lambda req, timeout=None: _FakeResp(b'{"id":"a0X1","success":true}'))
    res = CliRunner().invoke(main, ["run", "--suite", "all", "--export-salesforce"])
    assert res.exit_code == 0, res.output
    assert "a0X1" in res.output

    def fail(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "unauthorized", {}, io.BytesIO(b"bad token"))
    monkeypatch.setattr(sf.urllib.request, "urlopen", fail)
    res = CliRunner().invoke(main, ["run", "--suite", "all", "--export-salesforce"])
    assert res.exit_code == 2
    assert "HTTP 401" in res.output
