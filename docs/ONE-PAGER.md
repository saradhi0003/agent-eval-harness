# Agent Eval Harness: catch agent regressions in CI

A deterministic pre-merge check that fails a pull request when an agent change breaks data lineage, leaks personal data, or slows down.

Built by Raghu Ramaraju · [github.com/saradhi0003](https://github.com/saradhi0003)

Fictional data · personal project

Visual one-pager: [one-pager.html](one-pager.html) · [one-pager.png](one-pager.png)

## What it is

A test harness that runs before an agent change is merged. It checks Data 360 lineage, personal-data handling, failure recovery and golden traces, with no live org and no LLM judge.

## The idea

Agent changes can drop a field, leak personal data, or regress a known-good trace. Those failures should stop the pull request with a report a reviewer can read, without calling a live org or asking an LLM to judge the result.

## How it works in 4 steps

1. **Change.** A pull request or data-model diff comes in.
2. **Check.** Five analyzers run: lineage, PII, faults, golden traces, dunning.
3. **Verdict.** The CI gate passes or fails with a clear list of reasons.
4. **Report.** A JSON report is saved for reviewers.

## Key features

- **Lineage analyzer.** Flags dropped or renamed fields before they break agents.
- **PII checks.** Fails the build on unmasked personal data.
- **Fault simulator.** Replays pipeline failures and checks recovery.
- **Golden traces.** Compares agent traces to a known-good baseline.
- **No LLM judge.** Every gate is a rule or threshold, so results repeat.
- **Offline.** Runs on synthetic data with no live org.

## Tech stack

- Python 3.11
- pytest
- GitHub Actions
- JSON reports
- Synthetic fixtures

## Demo

Static sample-report page in the repository: [demo/index.html](../demo/index.html).

Serve it locally:

```bash
python3 -m http.server 8000 --directory demo
```

GitHub Pages is not enabled for this repository, so there is no hosted demo URL.

## What's live vs next

**Live today**

- CLI and CI gate
- Five analyzers with tests

**Next**

- More eval packs
- Hosted report viewer
