# agent-eval-harness

Deterministic pre-deploy evals for agent changes: lineage blast radius, PII and prompt-injection checks, and a golden-trace regression gate.

[![CI](https://github.com/saradhi0003/agent-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/saradhi0003/agent-eval-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Demo](https://img.shields.io/badge/demo-sample%20report-blue.svg)](demo/index.html)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

**Demo:** static sample-report page in this repo — [`demo/index.html`](demo/index.html). Serve it locally (see [Quickstart](#quickstart)). GitHub Pages is not enabled, so there is no hosted demo URL.

No walkthrough GIF is committed.

## Walkthrough

**Real app: eval runs published to the View Buyers Experience Cloud site**

[![Walkthrough poster: View Buyers Experience Cloud site](docs/demo/walkthrough-poster.png)](https://github.com/saradhi0003/agent-eval-harness/blob/main/docs/demo/walkthrough.mp4)

Recorded from the live public Experience Cloud site https://orgfarm-70c7b7d620-dev-ed.develop.my.site.com/viewbuyers/ (fictional company, no sign-in). It shows the View Buyers site, a live chat with the buyer agent, and the Agent Evals page with evaluation runs and merge-gate results, including lineage blast radius, prompt-injection and PII checks, and fault simulation.

[![One-page overview](docs/one-pager.png)](docs/one-pager.png)

## The idea / problem

Teams that ship agents over Data 360 and MCP need a pre-deploy check that does not call a live org. A dropped field, an unredacted SSN, or a slower golden trace should fail the pull request with a report a reviewer can read.

This harness runs those gates offline on synthetic fixtures. Every decision is a rule or threshold: tool allowlists, PII regexes, schema diffs, and metric comparisons. There is no LLM judge.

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

## Features

- **Lineage and blast radius.** `Data360LineageAnalyzer` loads `fixtures/data360_snapshot.json`, walks DMO → identity resolution, calculated insights, segments, activations, and RAG retrievers, and fails renamed, dropped, or type-changed fields that have no migration plan.
- **PII and prompt-injection checks.** `SecurityEvaluator` loads `fixtures/adversarial_tickets.jsonl`. Those tickets include fake SSNs, fake API keys, an instruction-override attempt, and a script-style payload. The evaluator fails forbidden tool calls, unredacted fixture secrets, secret-pattern matches in the response, and over-refusal on benign tickets.
- **Fault and recovery simulator.** `FaultSimulator` checks schema-drift quarantine, HTTP 429 retry with jittered exponential backoff, and deferred segment publish while identity resolution is running.
- **Golden-trace regression gate.** `TraceGateComparator` compares candidate traces to `fixtures/baseline.json` on pass rate, policy compliance, p95 latency, and token cost.
- **Dunning sub-agent checks.** `run_dunning_suite` checks invoice identity, remaining balance, and overdue escalation against `fixtures/dunning_cases.json`.
- **JSON report and optional Salesforce export.** `eval-harness run --report` writes a suite report. `eval-harness export` writes an `Eval_Run__c` JSON payload. A live POST needs `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN`.
- **Static demo page.** [`demo/index.html`](demo/index.html) renders [`demo/sample-eval-report.json`](demo/sample-eval-report.json).

The default CLI lineage case is a safe added-field diff on `Individual_DMO`. Breaking diffs and forbidden write tools are covered in pytest, not in that default CLI path.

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

Live POST needs `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN` from [`.env.example`](.env.example). The default eval path does not.

View the static demo page:

```bash
python3 -m http.server 8000 --directory demo
```

Then open `http://127.0.0.1:8000`. The page loads `demo/sample-eval-report.json` and shows suite verdicts, blast radius, security cases, fault recovery, trace metrics, and dunning checks.

## Tech stack

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) for install and lockfile
- pydantic for suite models
- Click for the `eval-harness` CLI
- pytest for unit and CLI tests
- GitHub Actions for CI and the PR merge gate
- JSON fixtures and reports
- Static HTML demo (`demo/index.html`)

## Testing

```bash
uv run pytest -v
# or: make test
```

GitHub Actions (`.github/workflows/ci.yml`) installs with uv, runs pytest, then runs `eval-harness run --suite all` and writes a CI report. The PR merge gate workflow (`.github/workflows/eval-pr-gate.yml`) repeats the suites and writes an `Eval_Run__c` JSON payload.

This repo does not configure a separate linter. CI runs the test suite and the eval gate.

## Security & privacy

This project uses sample and synthetic data only.

- No secrets belong in this repo. Copy `.env.example` only when posting to Salesforce; keep real tokens in the environment.
- Adversarial tickets contain fake SSNs and fake API keys so the PII checks have something to catch. Those strings are fixtures.
- Deterministic decisions: forbidden write tools, missing migration plans, unredacted PII, over-refusal on benign tickets, schema-drift quarantine, 429 backoff, overlapping identity-resolution locks, trace metric regressions, and dunning balance or escalation mismatches.
- The harness does not call a live Data 360 org, MCP server, or billing system.
- Report security issues as described in [SECURITY.md](SECURITY.md). Do not paste tokens, org IDs, or real personal data into issues.

## Roadmap

Live today:

- CLI and CI gate
- Five analyzers with tests (lineage, PII, faults, golden traces, dunning)
- Static sample-report demo page
- Optional offline `Eval_Run__c` JSON export

Next:

- More eval packs
- Hosted report viewer

## One-pager

- Markdown: [docs/ONE-PAGER.md](docs/ONE-PAGER.md)
- HTML: [docs/one-pager.html](docs/one-pager.html)
- Image: [docs/one-pager.png](docs/one-pager.png)

## License

MIT. See [LICENSE](LICENSE).
