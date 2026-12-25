# Quality Gates

## CI gates today

[.github/workflows/ci.yml](../../.github/workflows/ci.yml) runs for pull requests and pushes to `main`, on Ubuntu and Windows with Python 3.11:

- All sources compile
- `scripts/validate_project.py` passes: required files, versions, and markers, including [openapi/openapi.yaml](../../openapi/openapi.yaml)
- `scripts/validate_golden_suite.py` passes
- All tests in `tests/` pass, with Chromium and Obscura installed

## CI gates to add (not implemented)

- Linting/formatting checks ([../standards/STYLE_GUIDE.md](../standards/STYLE_GUIDE.md))
- Validation of the OpenAPI document against the OpenAPI standard
- Scan of the diff for strings that look like secrets

## Release gates (target)
There is no staging environment and no automatic check for these. Go through them by hand:

- System + E2E tests pass
- No open severity-1 bugs (including any [invariant](../decisions/INVARIANTS.md) violation)
- [Benchmarks](BENCHMARKS.md) show no regression beyond an agreed threshold vs. the previous release
- Security review sign-off for any change touching browser execution, credential handling, or data storage/retention

## Milestone gates
See [../build-plan/MILESTONES.md](../build-plan/MILESTONES.md) — a milestone cannot be marked complete until its exit criteria and the standard release gates above both pass.
