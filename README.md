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
