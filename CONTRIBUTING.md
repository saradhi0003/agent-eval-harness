# Contributing

Thanks for helping improve agent-eval-harness. This is a personal project. Changes should stay accurate to what the code does and should use synthetic fixtures only.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```bash
git clone https://github.com/saradhi0003/agent-eval-harness.git
cd agent-eval-harness
uv sync --dev
```

## Run the harness and tests

```bash
uv run eval-harness run --suite all --report reports/sample-eval-report.json
uv run pytest -v
```

Optional offline Salesforce payload:

```bash
uv run eval-harness export --suite all --output eval_run.json
```

## Pull requests

1. Branch from `master`.
2. Keep fixtures synthetic. Do not add real personal data, credentials, or live-org identifiers.
3. Update tests when you change a gate, CLI flag, or report field.
4. If you change the sample report, regenerate it with the command above and copy it to `demo/sample-eval-report.json` when the demo page should match (`make demo`).
5. Open a pull request that describes the behavior change and the commands you ran.

CI runs pytest and `eval-harness run --suite all`. This repository does not configure a separate linter.

## Code of conduct

Be precise and respectful. Do not paste secrets or private customer data into issues or pull requests.
