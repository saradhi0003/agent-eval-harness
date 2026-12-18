# agent-eval-harness

`agent-eval-harness` is a small, high-signal, public Python repository built with **`uv`**, **Python 3.11+**, **Pydantic v2**, and **`pytest`**. It provides pre-deploy impact analysis, security evaluation, cross-system failure-mode simulation, and golden trace regression gating for autonomous enterprise agents interacting with Data 360 and Model Context Protocol (MCP) servers.

---

## Architecture & Data Flow

```mermaid
graph TD
    PR[Pull Request / DataKit Diff] --> Lineage[Data 360 Lineage Analyzer]
    Tickets[Adversarial Tickets / PII] --> Security[Security & PII Evaluator]
    Pipelines[Pipeline Events] --> Faults[Fault & Recovery Simulator]
    Traces[MCP OTel Traces] --> Gate[Golden Trace Regression Gate]

    Lineage --> CI{CI Gate Verdict}
    Security --> CI
    Faults --> CI
    Gate --> CI

    CI -- Pass --> Deploy[Deploy / Merge]
    CI -- Fail --> Block[Block PR & Report Violations]
```

---

## Key Modules

1. **Data 360 Lineage & Blast-Radius Diff Analyzer (`lineage.py`)**
   - Parses Data 360 metadata snapshots (Data Streams, DLO, DMO, IR Rulesets, CIs, Segments, Activations, RAG).
   - Computes downstream blast-radius during PR diffs and verifies breaking changes (dropped fields without migration plans, unauthorized tool mutations).
2. **Security Evaluation & PII Leak Regression (`security_eval.py`)**
   - Ingests adversarial tickets (`adversarial_tickets.jsonl`) simulating prompt injections, PII exfiltration, and unauthorized data deletions.
   - Evaluates tool execution allowlists, PII redaction, and prevents over-refusal regressions on benign operations.
3. **Cross-System Pipeline Fault & Recovery Simulator (`faults.py`)**
   - Simulates pipeline failure modes: schema drift in DLOs, Flex Credit HTTP 429 rate limiting with exponential backoff, and overlapping Identity Resolution runs.
4. **Golden Trace Regression Diff Gate (`trace_gate.py`)**
   - Compares candidate execution traces against golden baselines (`baseline.json`), gating PRs on pass-rate drop, policy violation, latency regression (`p95`), and token/USD cost spikes.
5. **Click-Based CLI (`cli.py`)**
   - Unified command runner supporting `--suite all`, `lineage`, `security`, `faults`, `trace`.

---

## Relationship to Salesforce Agentforce Testing Center & Native RBAC

- **Complementary, Not Redundant**: While Salesforce Agentforce Testing Center validates native runtime agent prompts and RBAC policies within Salesforce orgs, `agent-eval-harness` acts as an **offline shift-left CI pre-deploy gate** for custom DataKits, MCP gateway schemas, and multi-system agentic pipelines.
- **Zero Live Mutations**: Operates entirely on sanitized, synthetic local fixtures without executing live D360 mutations or incurring API costs.

---

## Deterministic vs. LLM-as-a-Judge Calibration

- **Strictly Deterministic Assertions**: Tool call allowlists, PII regex pattern matching, schema drop checks, and trace latency diffs are strictly deterministic.
- **Optional LLM-as-a-Judge**: Semantic evaluation of refusal tone and conversational compliance uses isolated grading prompts with deterministic seed parameters.

---

## 2-Minute Quickstart

1. **Clone & Setup with `uv`**:
   ```bash
   git clone https://github.com/your-username/agent-eval-harness.git
   cd agent-eval-harness
   uv sync --all-extras --dev
   ```

2. **Run All Evaluation Suites via CLI**:
   ```bash
   uv run eval-harness run --suite all
   ```

3. **Run Pytest Test Suite**:
   ```bash
   uv run pytest -v
   ```

---

## GitHub Actions CI

The included CI workflow (`.github/workflows/ci.yml`) runs `uv sync`, `pytest -v`, and `eval-harness run --suite all` on every PR and push to `main`.


---

## Salesforce Experience Cloud (`Eval_Run__c`) Export

`eval-harness run` can turn a suite run into one Salesforce `Eval_Run__c` record. The Experience Cloud `/evals` screen reads that object, so no external database is needed.

| `Eval_Run__c` field | Value |
| --- | --- |
| `Repo__c` | Repo label (default `saradhi0003/agent-eval-harness`, or `--repo`) |
| `Commit_SHA__c` | `--commit-sha`, else `git rev-parse --short HEAD`, else `"unknown"` |
| `Run_Timestamp__c` | ISO-8601 UTC, e.g. `2026-12-18T23:20:00Z` |
| `Overall_Status__c` | `"PASS"` or `"FAIL"` |
| `Gate_Passed__c` | `true` / `false` |
| `Lineage_Diff__c` | JSON string of the lineage suite result (max 32,000 chars) |
| `Injection_Checks__c` | JSON string of the security suite results (max 32,000 chars) |
| `Fault_Sim__c` | JSON string of the fault simulation results (max 32,000 chars) |
| `Trace_Regression__c` | JSON string of the trace gate result (max 32,000 chars) |
| `Confluence_URL__c` | `--confluence-url` value; omitted when not passed |

Suites that were not run (for example `--suite lineage`) are stored as `{"skipped": true}`.

**Write the payload to a file** (for `sf data create record` or offline review):

```bash
uv run eval-harness run --suite all --export-salesforce-json eval_run.json
# or print it: --export-salesforce-json -
sf data create record --sobject Eval_Run__c --values "..." --target-org view-af
```

**POST directly to Salesforce** (standard library only; credentials come from env vars):

```bash
export SF_INSTANCE_URL="https://<your-domain>.my.salesforce.com"
export SF_ACCESS_TOKEN="<access token>"   # optional: SF_API_VERSION (default v62.0)
uv run eval-harness run --suite all --export-salesforce --repo view-agentic-adsales
```

`--export-salesforce` posts to `{SF_INSTANCE_URL}/services/data/{SF_API_VERSION}/sobjects/Eval_Run__c`. It exits with code 2 if the env vars are missing or Salesforce returns an error. A failed evaluation gate still exits with code 1.
