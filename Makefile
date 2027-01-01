.PHONY: sync test eval report demo

sync:
	uv sync --dev

test:
	uv run pytest -v

eval:
	uv run eval-harness run --suite all --baseline fixtures/baseline.json --candidate fixtures/candidate_traces.jsonl

report:
	uv run eval-harness run --suite all --baseline fixtures/baseline.json --candidate fixtures/candidate_traces.jsonl --report reports/sample-eval-report.json --commit-sha sample

demo: report
	cp reports/sample-eval-report.json demo/sample-eval-report.json
