# Security policy

## Supported versions

Security fixes are applied to the default branch of this repository.

## Reporting a vulnerability

Open a GitHub issue that describes the impact without including secrets, tokens, org identifiers, or real personal data:

https://github.com/saradhi0003/agent-eval-harness/issues

Private vulnerability reporting is not enabled on this repository today. After it is enabled, the advisory form is:

https://github.com/saradhi0003/agent-eval-harness/security/advisories/new

Please include:

- The affected command, fixture, or workflow
- Steps to reproduce with synthetic data
- The expected vs actual gate result

## Scope and data handling

- This repository is a personal project that uses synthetic fixtures only.
- Do not commit Salesforce tokens, `.env` files, or live-org exports.
- Adversarial tickets in `fixtures/adversarial_tickets.jsonl` contain fake SSNs and fake API keys so the PII checks have sample strings to catch. Those values are fixtures.
- The default eval path is offline. Optional Salesforce export reads `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN` from the environment.

## Out of scope

Requests that ask maintainers to run the harness against a live production org, or to store real customer data in this repository, are out of scope.
