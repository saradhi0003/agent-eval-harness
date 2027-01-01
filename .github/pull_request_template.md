## Summary

Describe the behavior change. Keep claims limited to what the code, fixtures, and tests actually do.

## Test plan

- [ ] `uv sync --dev`
- [ ] `uv run pytest -v`
- [ ] `uv run eval-harness run --suite all --report reports/sample-eval-report.json`
- [ ] Fixtures remain synthetic; no secrets, real personal data, or live-org identifiers

## Notes

Optional Salesforce export still needs `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN`. The default eval path stays offline.
