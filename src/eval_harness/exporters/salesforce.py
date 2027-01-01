"""Export eval-harness suite results to the Salesforce ``Eval_Run__c`` custom object.

Used by the Experience Cloud ``/evals`` screen. Credentials are read only from
environment variables (``SF_INSTANCE_URL``, ``SF_ACCESS_TOKEN``, optional
``SF_API_VERSION``); nothing is hardcoded.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Union

DEFAULT_REPO = "saradhi0003/agent-eval-harness"
DEFAULT_API_VERSION = "v62.0"
SOBJECT = "Eval_Run__c"
MAX_JSON_CHARS = 32000

SUITE_FIELDS = {
    "lineage": "Lineage_Diff__c",
    "security": "Injection_Checks__c",
    "faults": "Fault_Sim__c",
    "trace": "Trace_Regression__c",
}
# Extra suites such as dunning stay in the JSON report; Eval_Run__c has no field for them.


class SalesforceExportError(Exception):
    """Raised when the Salesforce export cannot be completed."""


def detect_commit_sha(cwd: Optional[Union[str, Path]] = None) -> str:
    """Return the short git SHA of ``cwd`` (default: current dir), or ``"unknown"``."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        sha = out.stdout.strip()
        return sha if out.returncode == 0 and sha else "unknown"
    except Exception:
        return "unknown"


def utc_timestamp(now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_json(value: Any) -> str:
    """Serialize a suite result to a JSON string, safely capped at MAX_JSON_CHARS."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    if len(text) <= MAX_JSON_CHARS:
        return text
    # Keep the stored value valid JSON even when truncated.
    preview_len = MAX_JSON_CHARS - 200
    while True:
        wrapped = json.dumps(
            {"truncated": True, "original_chars": len(text), "preview": text[:preview_len]},
            ensure_ascii=False,
            sort_keys=True,
        )
        if len(wrapped) <= MAX_JSON_CHARS or preview_len <= 0:
            return wrapped
        preview_len = max(0, preview_len - (len(wrapped) - MAX_JSON_CHARS))


def build_eval_run_record(
    suite_results: Mapping[str, Any],
    *,
    repo: Optional[str] = None,
    commit_sha: Optional[str] = None,
    confluence_url: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """Map suite results into the ``Eval_Run__c`` field contract.

    ``suite_results`` maps suite names (``lineage``, ``security``, ``faults``,
    ``trace``) to a dict with at least a boolean ``passed`` key. Suites that were
    not run are stored as ``{"skipped": true}`` and do not affect the gate.
    """
    record: Dict[str, Any] = {
        "Repo__c": (repo or DEFAULT_REPO)[:120],
        "Commit_SHA__c": (commit_sha or detect_commit_sha())[:40],
        "Run_Timestamp__c": timestamp or utc_timestamp(),
    }
    ran = [name for name in SUITE_FIELDS if name in suite_results]
    extra = [
        name for name, value in suite_results.items()
        if name not in SUITE_FIELDS and isinstance(value, dict) and "passed" in value
    ]
    gate_passed = bool(ran or extra) and all(
        bool(suite_results[n].get("passed")) for n in ran + extra
    )
    record["Overall_Status__c"] = "PASS" if gate_passed else "FAIL"
    record["Gate_Passed__c"] = gate_passed
    for name, field in SUITE_FIELDS.items():
        value = suite_results[name] if name in suite_results else {"skipped": True}
        record[field] = _to_json(value)
    if confluence_url:
        record["Confluence_URL__c"] = confluence_url
    return record


def write_record_json(record: Mapping[str, Any], path: str) -> Optional[str]:
    """Write the record as JSON to ``path``; ``"-"`` returns it for stdout instead."""
    text = json.dumps(record, indent=2, ensure_ascii=False)
    if path == "-":
        return text
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text + "\n", encoding="utf-8")
    return None


def post_record(
    record: Mapping[str, Any],
    env: Optional[Mapping[str, str]] = None,
    timeout: float = 30.0,
) -> Dict[str, Any]:
    """POST the record to Salesforce REST ``sobjects/Eval_Run__c``.

    Returns the parsed Salesforce create response (``{"id": ..., "success": true}``).
    """
    env = os.environ if env is None else env
    instance = (env.get("SF_INSTANCE_URL") or "").strip().rstrip("/")
    token = (env.get("SF_ACCESS_TOKEN") or "").strip()
    missing = [n for n, v in (("SF_INSTANCE_URL", instance), ("SF_ACCESS_TOKEN", token)) if not v]
    if missing:
        raise SalesforceExportError(
            "Missing required environment variable(s): " + ", ".join(missing)
        )
    version = (env.get("SF_API_VERSION") or DEFAULT_API_VERSION).strip()
    url = f"{instance}/services/data/{version}/sobjects/{SOBJECT}"
    req = urllib.request.Request(
        url,
        data=json.dumps(record, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8") or "{}"
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        raise SalesforceExportError(f"Salesforce returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise SalesforceExportError(f"Could not reach Salesforce: {exc.reason}") from None
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        result = {"raw": body}
    if isinstance(result, dict) and result.get("success") is False:
        raise SalesforceExportError(f"Salesforce rejected the record: {body[:500]}")
    return result if isinstance(result, dict) else {"result": result}
