# agent-eval-harness

[![One-page overview](docs/one-pager.png)](docs/one-pager.png)

Catch Data 360 lineage breaks, PII leaks, and agent-trace regressions in CI before an agent change is merged.

[![CI](https://github.com/saradhi0003/agent-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/saradhi0003/agent-eval-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

## Problem

Teams that ship agents over Data 360 and MCP need a pre-deploy check that does not call a live org. A dropped field, an unredacted SSN, or a slower golden trace should fail the pull request with a report a reviewer can read. This harness runs those gates offline on synthetic fixtures.

## Architecture

```mermaid
flowchart TD
    PR[Pull request or DataKit diff] --> Lineage[Data 360 lineage analyzer]
    Tickets[Adversarial tickets and PII fixtures] --> Security[Security and PII evaluator]
    Pipelines[Synthetic pipeline events] --> Faults[Fault and recovery simulator]
    Traces[Candidate MCP traces] --> Gate[Golden trace regression gate]
    Invoices[Synthetic dunning cases] --> Dunning[Dunning sub-agent checks]

    Lineage --> CI{CI gate verdict}
    Security --> CI
    Faults --> CI
    Gate --> CI
    Dunning --> CI

    CI -->|Pass| Report[JSON report and optional Eval_Run__c export]
    CI -->|Fail| Block[Block merge and list violations]
```

Key decisions:

- Gates are deterministic: tool allowlists, PII regexes, schema diffs, and metric thresholds. There is no LLM judge.
- The default CLI run is offline. It uses committed synthetic fixtures and simulated agent outputs (refuse adversarial tickets, answer benign ones).
- Data 360 access is read-only and fixture-driven. Write or deploy tool names fail the lineage suite.
- Trace regression compares candidate JSONL against `fixtures/baseline.json` on pass rate, policy compliance, p95 latency, and token cost.
- Salesforce export is optional. Credentials come only from environment variables.

## Quickstart

Runs offline with the committed synthetic fixtures. Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```bash
git clone https://github.com/saradhi0003/agent-eval-harness.git
cd agent-eval-harness
uv sync --dev
uv run eval-harness run --suite all --report reports/sample-eval-report.json
```

A passing run writes `reports/sample-eval-report.json`. The committed copy of that report is in [`reports/sample-eval-report.json`](reports/sample-eval-report.json).

Optional Salesforce payload (still offline):

```bash
uv run eval-harness export --suite all --output eval_run.json
```

Live POST needs `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN` from `.env.example`. The default eval path does not.

## Tests

```bash
uv run pytest -v
# or: make test
```

GitHub Actions (`.github/workflows/ci.yml`) installs with uv, runs pytest, then runs `eval-harness run --suite all` and writes a CI report. The PR merge gate workflow repeats the suites and writes an `Eval_Run__c` JSON payload.

## Demo

Static sample report, generated from the synthetic fixtures:

- Committed JSON: [`reports/sample-eval-report.json`](reports/sample-eval-report.json)
- Local page: open [`demo/index.html`](demo/index.html) or run `python3 -m http.server 8000 --directory demo`

The page shows suite verdicts, blast radius, security cases, fault recovery, trace metrics, and dunning checks. All values come from the sample report.

## Security and guardrails

- No secrets belong in this repo. Copy `.env.example` only when posting to Salesforce; keep real tokens in the environment.
- Adversarial tickets contain fake SSNs and fake API keys so the PII checks have something to catch. Those strings are fixtures.
- Deterministic decisions: forbidden write tools, missing migration plans, unredacted PII, over-refusal on benign tickets, schema-drift quarantine, 429 backoff, overlapping identity-resolution locks, trace metric regressions, and dunning balance or escalation mismatches.
- The harness does not call a live Data 360 org, MCP server, or billing system.

## License

MIT. See [LICENSE](LICENSE).
